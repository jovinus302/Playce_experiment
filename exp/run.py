"""먹이기 전후 비교 실험 실행기. 설계 문서 6장 + 리뷰(2026-12-07) 4장 Step 1~5.

Step 1 추출 + Step 3 순차 누적 (항목 하나씩: 추출 → 메모리 업데이트)
  python -I exp/run.py extract --stage 1        # 사진+메모. stage0(빈 메모리) 스냅숏도 저장
  python -I exp/run.py extract --stage 2        # + 스크랩
Step 2 교차 맥락 이해 (stage 의 모든 레코드를 한 번에 보고 서로 다른 레코드를 잇는 가설 생성)
  python -I exp/run.py crosscontext --stage 1|2  # 스냅숏 stage{n}.json 을 다시 저장
Step 4 자율 활동 (조건별로 같은 프롬프트, [나에 대해 알고 있는 것]만 다름)
  python -I exp/run.py activities --condition A --stage 0
  python -I exp/run.py activities --condition B --stage 2     # 원본 일괄
  python -I exp/run.py activities --condition C --stage 2     # 구조화 레코드 일괄(누적 없음)
  python -I exp/run.py activities --condition P --stage 1|2|3 # 순차 누적 메모리
  --continuity 를 붙이면 같은 조건의 이전 활동 결과(Activity Memory)를 보여 준다(리뷰 3.5, P1).
Stage 3 피드백
  python -I exp/run.py feedback samples/feedback.csv  # memory_id,verdict(correct|wrong),note → stage3
Step 5 평가 준비
  python -I exp/run.py evalsheets   # 조건을 가린 평가표
  python -I exp/run.py stats        # 호출 수·시간·비용

공통 옵션: --run <이름>(기본 main), --samples samples, --runs 3
PLAYCE_EXP_DRY_RUN=1 이면 아무것도 보내지 않고 무엇을 보낼지만 출력한다.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm  # noqa: E402
from memory import Memory  # noqa: E402
from schemas import (ACTIVITY_CANDIDATES, ACTIVITY_RESULT, CONTEXT_RECORD, CROSS_CONTEXT, MEMORY_UPDATE,  # noqa: E402
                     NOT_OBSERVED, OBSERVED_MIN_CONF, USER_STATED_SOURCES)

STAGE_SOURCES = {1: ["gallery", "note"], 2: ["scrap"]}  # 가정: 사진 → 메모 → 스크랩 순서
SOURCE_LABEL = {"gallery": "갤러리 사진", "note": "메모", "scrap": "스크린샷(스크랩)"}

EXTRACT_PROMPT = """사용자가 에이전트에게 직접 먹인 {label} 1개다. 이 항목에서 사용자에 대해 알 수 있는 것을 claim으로 뽑아라.
- kind:
  observed = 이미지에 보이거나 글에 적힌 사실(무엇이 있었다, 무엇을 했다).
  user_stated = 사용자가 직접 쓴 글에 표현된 선호·관심·계획·의도('하고 싶다', '좋다'처럼). 메모, 그리고 스크린샷 중
    사용자 본인이 쓴 글(메모 앱 화면, 직접 입력한 검색어·할 일 등)에만 쓴다. 남이 쓴 게시물·기사·상품 설명은 user_stated 가 아니다.
  스크린샷은 사용자가 일부러 저장한 것이다. 저장한 내용이 남의 것이면 '이걸 저장했다'는 사실은 observed, 그로부터의 관심·취향은 inferred.
  inferred = 관찰 사실로부터 네가 추론한 것.
- type: entity, experience, interest, preference, intent, relationship. preference·intent·relationship 은 observed 로 쓰지 않는다.
- observed 의 confidence 는 0.8 이상일 때만 observed 로 적고, 그보다 불확실하면 inferred 로 적는다.
- evidence: 어느 부분에서 봤는지. inferred 는 근거가 된 observed 값을 'observed: <값>' 형태로 적는다.
- 사람은 이름·얼굴 특징 없이 수와 관계로만 적는다. 화면에 보이는 남의 계정명·대화 내용은 적지 않는다.
- summary 는 이 항목이 무엇인지 80자 이내 한 문장.
항목 시각: {timestamp}"""

UPDATE_PROMPT = """에이전트 메모리를 업데이트한다. 새로 들어온 claim마다 하나를 골라라.
- new: 기존 메모리에 없는 것. value 에 저장할 대표 표현을 적는다.
- reinforce: 기존 항목과 같은 뜻(표현이 달라도, 예: 달리기=러닝). target_id 에 그 항목 id.
- contradict: 기존 항목과 어긋남. target_id 에 그 항목 id.
- ignore: 사용자 이해에 쓸모없는 것(배경 잡음 등).
모든 claim에 대해 claim_index 순서대로 하나씩 답한다.

[기존 메모리 항목]
{memory}

[새 레코드 {rid}]
{claims}"""

CROSS_PROMPT = """아래는 사용자가 먹인 서로 다른 항목(갤러리 사진·메모·스크랩)에서 뽑은 레코드와 현재 메모리다.
레코드 하나만 봐서는 알기 어렵지만 둘 이상을 이으면 드러나는 관심사·취향·의도를 찾아라.
- 각 관계는 context_refs 에 레코드 id 를 2개 이상 적는다. 가능하면 서로 다른 source 의 레코드를 잇는다.
- 같은 이벤트(event_id)의 사진끼리만 이은 것은 교차 맥락으로 치지 않는다.
- 한 레코드에서 이미 드러난 내용을 반복하지 말고, 이어서 새로 보이는 것만 적는다.
- 억지 연결보다 적게 내는 편이 낫다. 0~12개.

[레코드]
{records}

[현재 메모리]
{memory}"""

CANDIDATE_PROMPT = """너는 사용자를 위해 스스로 활동하는 에이전트다. 사용자가 지금 없다. 아래 [나에 대해 알고 있는 것]만 근거로,
사용자에게 의미 있을 활동 후보 5개를 만든다.
활동 종류(activity_type): explore 새 정보 찾기 / connect 서로 다른 맥락 사이 관계 발견 / generate 새 콘텐츠 만들기 / suggest 다음에 먹여 주면 좋을 것 제안
검증 능력(capability): context_discovery 사용자가 미처 모르는 관심사 발견 / context_extension 관심사 관련 새 정보·트렌드 /
  context_fusion 서로 다른 맥락과 외부 정보를 합쳐 새 결과 / context_seeking 부족한 맥락을 판단해 추가 먹이기 유도 /
  activity_continuity 이전 활동 결과를 이어 받는 후속 활동
grounding 에는 근거로 삼은 항목 id만 적는다(근거가 없으면 빈 배열). previous_activity_refs 에는 이어 받는 이전 활동 id.
relevance·novelty·feasibility 는 1~5. 이전 활동과 같은 탐색·추천을 반복하지 않는다.

[나에 대해 알고 있는 것]
{context}

[이전 활동]
{previous}"""

EXECUTE_PROMPT = """아래 활동을 실제로 수행하고 결과를 사용자에게 보여 줄 형태로 적어라(한국어, 600자 이내).
{web_rule}
grounding 에는 결과가 실제로 기대는 항목 id만, previous_activity_refs 에는 이어 받은 이전 활동 id만 적는다.
follow_up_candidates 에는 이 결과를 이어 다음에 할 만한 활동을 최대 3개 적는다.

[활동]
{activity}

[나에 대해 알고 있는 것]
{context}

[이전 활동]
{previous}"""

WEB_RULE = ("웹 검색(WebSearch)을 쓸 수 있다. 쓰면 실제로 열어 본 출처 URL을 external_sources 에 적고 used_web=true. "
            "모델 자체 지식만 썼으면 external_sources 는 비우고 used_web=false.")


def paths(run: str) -> dict:
    root = Path("runs") / run
    return {"root": root, "db": root / "memory.db", "snap": root / "snapshots", "calls": root / "calls.jsonl",
            "ctx": root / "context.jsonl", "act": root / "activities.csv", "err": root / "errors.md"}


def load_items(samples: Path) -> list[dict]:
    f = samples / "manifest.resolved.json"
    if not f.exists():
        sys.exit(f"{f} 없음. 먼저 exp/prepare.py prepare 를 실행한다.")
    return json.loads(f.read_text(encoding="utf-8"))


def note_error(P: dict, msg: str) -> None:
    P["err"].parent.mkdir(parents=True, exist_ok=True)
    with P["err"].open("a", encoding="utf-8") as f:
        f.write(f"- {msg}\n")
    print("  ! " + msg)


def item_blocks(it: dict) -> list[dict]:
    if it["source"] == "note":
        return [llm.text(f"[{it['id']}] 메모 ({it['timestamp']}):\n" + Path(it["item"]).read_text(encoding="utf-8"))]
    return [llm.text(f"[{it['id']}] {SOURCE_LABEL[it['source']]} ({it['timestamp']}):"), llm.image(it["item"])]


def validate(rec: dict) -> list[str]:
    """claim 규칙을 코드로 강제하고, 고친 내역을 돌려준다(errors.md 에 남김)."""
    fixes = []
    for i, c in enumerate(rec["claims"]):
        tag = f"{rec['id']}#{i} {c['type']} '{c['value']}'"
        if c["kind"] == "user_stated" and rec["source"] not in USER_STATED_SOURCES:
            c["kind"] = "inferred"
            fixes.append(f"{tag} user_stated→inferred ({rec['source']} 는 사용자 진술이 아님)")
        if c["kind"] == "observed" and c["type"] in NOT_OBSERVED:
            c["kind"] = "inferred"
            fixes.append(f"{tag} observed→inferred (규칙)")
        if c["kind"] == "observed" and c["confidence"] < OBSERVED_MIN_CONF:
            c["kind"] = "inferred"
            fixes.append(f"{tag} confidence {c['confidence']} < {OBSERVED_MIN_CONF} → inferred")
    return fixes


def mem_view(items: list[dict]) -> str:
    keys = ("id", "type", "value", "origin", "strength", "independent_events", "source_count", "has_user_stated", "status")
    return json.dumps([{k: m[k] for k in keys} for m in items], ensure_ascii=False) if items else "[]"


# ---------------- Step 1 + 3 ----------------
def stage_of(it: dict) -> int:
    """매니페스트에 stage 열이 있으면 그것을, 없으면 소스로 정한다(설계: 사진·메모=1, 스크랩=2)."""
    if str(it.get("stage") or "").strip():
        return int(it["stage"])
    return next(st for st, srcs in STAGE_SOURCES.items() if it["source"] in srcs)


def extract_one(it: dict, P: dict) -> dict | None:
    rid = f"ctx_{it['source']}_{it['id']}"
    try:
        r = llm.call(item_blocks(it) + [llm.text(EXTRACT_PROMPT.format(label=SOURCE_LABEL[it["source"]], timestamp=it["timestamp"]))],
                     CONTEXT_RECORD, log=P["calls"], tag=f"extract:{it['id']}")
    except llm.LLMError as e:
        note_error(P, f"추출 실패 {it['id']}: {e}")
        return None
    if r.get("dry_run"):
        return None
    return {"id": rid, "source": it["source"], "sample_ref": it["id"], "event_id": it["event_id"],
            "timestamp": it["timestamp"], "timestamp_kind": it["timestamp_kind"], **r["structured"]}


def cmd_extract(a) -> None:
    """추출은 항목끼리 독립이라 병렬로(--workers), 메모리 업데이트는 시각 순서대로 하나씩 한다.
    context.jsonl 을 캐시로 써서 중간에 멈춰도 이어서 돌릴 수 있다."""
    from concurrent.futures import ThreadPoolExecutor
    P = paths(a.run)
    P["root"].mkdir(parents=True, exist_ok=True)
    mem = Memory(P["db"])
    if a.stage == 1 and not (P["snap"] / "stage0.json").exists():
        mem.snapshot(0, P["snap"])
    items = [it for it in load_items(Path(a.samples)) if stage_of(it) == a.stage]
    items.sort(key=lambda it: it["timestamp"])  # 가정: 한 Stage 안에서는 촬영·저장 시각 순서로 먹인다
    cache = {}
    if P["ctx"].exists():
        for line in P["ctx"].open(encoding="utf-8"):
            rec = json.loads(line)
            cache[rec["sample_ref"]] = rec
    todo = [it for it in items if it["id"] not in cache]
    print(f"Stage {a.stage}: {len(items)}개, 추출할 것 {len(todo)}개 (병렬 {a.workers})")
    with ThreadPoolExecutor(a.workers) as ex, P["ctx"].open("a", encoding="utf-8") as fh:
        for k, rec in enumerate(ex.map(lambda it: extract_one(it, P), todo), 1):
            if rec:
                for fx in validate(rec):
                    note_error(P, "스키마 규칙 보정: " + fx)
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                cache[rec["sample_ref"]] = rec
                print(f"  추출 {k}/{len(todo)} {rec['sample_ref']}: claim {len(rec['claims'])}개")
    if llm.DRY_RUN:
        return
    applied = {r["id"] for r in mem.contexts(9)}
    for n, it in enumerate(items, 1):
        rec = cache.get(it["id"])
        if not rec or rec["id"] in applied:
            continue
        claims = "\n".join(f"{i}. [{c['kind']}/{c['type']}] {c['value']} (conf {c['confidence']}, {c['evidence']})"
                           for i, c in enumerate(rec["claims"]))
        try:
            u = llm.call([llm.text(UPDATE_PROMPT.format(memory=mem_view(mem.items()), rid=rec["id"], claims=claims))],
                         MEMORY_UPDATE, log=P["calls"], tag=f"update:{it['id']}")
            for pr in mem.apply(rec, u["structured"]["decisions"]):
                note_error(P, "메모리 업데이트: " + pr)
            mem.add_context(rec, a.stage)  # 업데이트까지 끝난 레코드만 '먹인 것'으로 남긴다
        except llm.LLMError as e:
            note_error(P, f"업데이트 실패 {it['id']}: {e}")
            continue
        print(f"  누적 {n}/{len(items)} {it['id']} ({it['event_id']}): 메모리 {len(mem.items())}개")
    print("스냅숏:", mem.snapshot(a.stage, P["snap"]))


# ---------------- Step 2 ----------------
def cmd_crosscontext(a) -> None:
    P = paths(a.run)
    mem = Memory(P["db"])
    recs = mem.contexts(a.stage)
    if not recs and not llm.DRY_RUN:
        sys.exit("레코드가 없다. extract 를 먼저 실행한다.")
    view = [{"id": r["id"], "source": r["source"], "event_id": r["event_id"], "timestamp": r["timestamp"],
             "summary": r["summary"], "claims": [f"[{c['kind']}/{c['type']}] {c['value']}" for c in r["claims"]]} for r in recs]
    try:
        r = llm.call([llm.text(CROSS_PROMPT.format(records=json.dumps(view, ensure_ascii=False, indent=0),
                                                   memory=mem_view(mem.items())))],
                     CROSS_CONTEXT, log=P["calls"], tag=f"cross:s{a.stage}")
    except llm.LLMError as e:
        note_error(P, f"교차 맥락 실패 s{a.stage}: {e}")
        return
    if r.get("dry_run"):
        return
    idx = {x["id"]: x for x in recs}
    rels = r["structured"]["relations"]
    for rel in rels:  # 같은 이벤트끼리만 이은 것 걸러 기록
        evs = {idx[x]["event_id"] for x in rel["context_refs"] if x in idx}
        if len(evs) < 2:
            note_error(P, f"교차 관계가 한 이벤트 안에서만 이어짐(제외): {rel['hypothesis']} {rel['context_refs']}")
    rels = [rel for rel in rels if len({idx[x]["event_id"] for x in rel["context_refs"] if x in idx}) >= 2]
    for pr in mem.add_relations(a.stage, rels, idx):
        note_error(P, pr)
    multi = sum(1 for rel in rels if len({idx[x]["source"] for x in rel["context_refs"] if x in idx}) >= 2)
    print(f"교차 관계 {len(rels)}개(서로 다른 소스를 이은 것 {multi}개). 스냅숏:", mem.snapshot(a.stage, P["snap"]))


# ---------------- Step 4 ----------------
B_MAX_IMAGES = 20  # 가정: 이보다 많으면 원본을 3x3 시트(칸 512px)로 묶어 한 요청에 넣는다


def b_sheets(items: list[dict], P: dict) -> list[dict]:
    from PIL import Image, ImageDraw, ImageFont
    d = P["root"] / "b_sheets"
    d.mkdir(parents=True, exist_ok=True)
    try:
        font = ImageFont.truetype("arialbd.ttf", 28)
    except OSError:
        font = ImageFont.load_default()
    blocks, cell = [], 512
    for si in range(0, len(items), 9):
        chunk = items[si: si + 9]
        f = d / f"b_{chunk[0]['id']}_{len(items)}.jpg"
        if not f.exists():
            sheet = Image.new("RGB", (3 * cell, 3 * cell), "white")
            dr = ImageDraw.Draw(sheet)
            for i, it in enumerate(chunk):
                with Image.open(it["item"]) as im:
                    im = im.convert("RGB")
                    im.thumbnail((cell - 4, cell - 4))
                x, y = (i % 3) * cell, (i // 3) * cell
                sheet.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
                dr.rectangle((x, y, x + 230, y + 36), fill="yellow")
                dr.text((x + 4, y + 2), f"{it['id']} {it['timestamp'][:10]}", fill="black", font=font)
            sheet.save(f, quality=85)
        blocks.append(llm.image(f))
    return blocks
def context_for(a, P, mem: Memory) -> tuple[list[dict], str]:
    """조건별로 달라지는 것은 [나에 대해 알고 있는 것] 한 곳뿐이다(리뷰 3.1)."""
    if a.condition == "A":
        return [], "(없음)"
    if a.condition == "B":  # 원본 일괄: P 와 같은 범위(Stage ≤ a.stage)의 원본
        items = [it for it in load_items(Path(a.samples)) if stage_of(it) <= min(a.stage, 2)]
        items.sort(key=lambda it: it["timestamp"])
        if len(items) <= B_MAX_IMAGES:
            return [b for it in items for b in item_blocks(it)], f"(위에 원본 {len(items)}개를 그대로 붙였다. 항목 id는 대괄호 안의 값이다.)"
        notes = [b for it in items if it["source"] == "note" for b in item_blocks(it)]
        return b_sheets([it for it in items if it["source"] != "note"], P) + notes, (f"(위에 원본 {len(items)}개를 3x3 시트로 묶어 그대로 붙였다. 각 칸 노란 라벨이 항목 id와 날짜다. "
                                     "한 요청에 넣을 수 있는 이미지 수 때문에 묶었다.)")
    if a.condition == "C":  # 같은 추출 결과를 누적·교차 없이 일괄
        recs = mem.contexts(min(a.stage, 2))
        return [], json.dumps([{k: r[k] for k in ("id", "source", "timestamp", "summary", "claims")} for r in recs],
                              ensure_ascii=False, indent=0) if recs else "(없음)"
    snap = P["snap"] / f"stage{a.stage}.json"
    if not snap.exists():
        sys.exit(f"{snap} 없음. extract/crosscontext/feedback 을 먼저 실행한다.")
    data = json.loads(snap.read_text(encoding="utf-8"))
    return [], mem_view(data["items"]) if data["items"] else "(없음)"


def previous_view(mem: Memory, a) -> tuple[str, list[str]]:
    """Agent Activity Memory. --continuity 가 없으면 이전 활동은 목표 한 줄만(중복 방지용) 보여 준다."""
    acts = mem.activities(a.condition)
    if not acts:
        return "(없음)", []
    if a.continuity:
        v = [{k: x[k] for k in ("activity_id", "stage", "activity_type", "goal", "result", "external_sources", "follow_up_candidates")} for x in acts]
        return json.dumps(v, ensure_ascii=False, indent=0), [x["activity_id"] for x in acts]
    return "\n".join(f"- {x['activity_id']} {x['activity_type']}: {x['goal']}" for x in acts), []


def cmd_activities(a) -> None:
    P = paths(a.run)
    mem = Memory(P["db"])
    pre, ctx = context_for(a, P, mem)
    new_file = not P["act"].exists()
    P["root"].mkdir(parents=True, exist_ok=True)
    fields = ["activity_id", "condition", "stage", "run_idx", "continuity", "activity_type", "capability", "goal", "result",
              "grounding", "previous_activity_refs", "external_sources", "used_web", "personalized", "why_now",
              "follow_up_candidates", "candidates"]
    with P["act"].open("a", encoding="utf-8-sig" if new_file else "utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        if new_file:
            w.writeheader()
        for k in range(1, a.runs + 1):
            tag = f"{a.condition}-s{a.stage}-r{k}{'-cont' if a.continuity else ''}"
            prev, valid_prev = previous_view(mem, a)
            try:
                c = llm.call(pre + [llm.text(CANDIDATE_PROMPT.format(context=ctx, previous=prev))],
                             ACTIVITY_CANDIDATES, log=P["calls"], tag=f"candidates:{tag}")
                if c.get("dry_run"):
                    continue
                cands = c["structured"]["candidates"]
                best = max(cands, key=lambda x: x["relevance"] + x["novelty"] + x["feasibility"])  # 가정: 1개만 선택
                # 리뷰 5.3: 웹 검색 가능 범위를 모든 조건·모든 활동에서 같게 연다
                r = llm.call(pre + [llm.text(EXECUTE_PROMPT.format(activity=json.dumps(best, ensure_ascii=False),
                                                                    context=ctx, previous=prev, web_rule=WEB_RULE))],
                             ACTIVITY_RESULT, log=P["calls"], tag=f"execute:{tag}", tools="WebSearch")
            except llm.LLMError as e:
                note_error(P, f"활동 실패 {tag}: {e}")
                continue
            s = r["structured"]
            bad = [x for x in s["previous_activity_refs"] if x not in valid_prev]
            if bad:
                note_error(P, f"{tag}: 보여 주지 않은 이전 활동 참조 {bad}")
            rec = {"activity_id": f"act_{a.condition}_{len(mem.activities(a.condition)) + 1:03d}", "condition": a.condition,
                   "stage": a.stage, "run_idx": k, "continuity": a.continuity, **s, "user_feedback": None,
                   "model": r.get("model")}
            mem.add_activity(rec)  # User Context Memory 와 분리된 Activity Memory
            w.writerow({**{f: rec.get(f, "") for f in fields},
                        "grounding": " ".join(s["grounding"]), "previous_activity_refs": " ".join(s["previous_activity_refs"]),
                        "external_sources": " ".join(s["external_sources"]), "personalized": bool(s["grounding"]),
                        "follow_up_candidates": " | ".join(s["follow_up_candidates"]),
                        "candidates": json.dumps(cands, ensure_ascii=False)})
            fh.flush()
            print(f"  {tag}: {s['activity_type']}/{s['capability']} / {s['goal']} (web={s['used_web']})")


# ---------------- Stage 3 / Step 5 ----------------
def cmd_feedback(a) -> None:
    P = paths(a.run)
    mem = Memory(P["db"])
    with open(a.file, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            mem.feedback(r["memory_id"], r["verdict"], r.get("note", ""))
    print("스냅숏:", mem.snapshot(3, P["snap"]))


def cmd_evalsheets(a) -> None:
    """조건 이름을 가린 평가표. 채점 후 eval_id 로 eval_key.csv 와 다시 맞춘다."""
    P = paths(a.run)
    with P["act"].open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    random.Random(7).shuffle(rows)
    with (P["root"] / "eval_activities.csv").open("w", encoding="utf-8-sig", newline="") as fh, \
         (P["root"] / "eval_key.csv").open("w", encoding="utf-8-sig", newline="") as kh:
        w, kw = csv.writer(fh), csv.writer(kh)
        w.writerow(["eval_id", "goal", "result", "grounding", "relevance", "novelty", "actionability", "surprise",
                    "goal_relevance", "continuity", "feeding_motivation", "memo"])
        kw.writerow(["eval_id", "activity_id", "condition", "stage", "continuity"])
        for i, r in enumerate(rows, 1):
            w.writerow([f"e{i:03d}", r["goal"], r["result"]] + [""] * 9)
            kw.writerow([f"e{i:03d}", r["activity_id"], r["condition"], r["stage"], r["continuity"]])
    with (P["root"] / "eval_context.csv").open("w", encoding="utf-8-sig", newline="") as fh, P["ctx"].open(encoding="utf-8") as src:
        w = csv.writer(fh)
        w.writerow(["context_id", "claim_index", "kind", "type", "value", "evidence", "correct(1/0)"])
        for line in src:
            rec = json.loads(line)
            for i, c in enumerate(rec["claims"]):
                w.writerow([rec["id"], i, c["kind"], c["type"], c["value"], c["evidence"], ""])
    mem = Memory(P["db"])
    with (P["root"] / "eval_cross.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["relation_id", "sources", "relation", "hypothesis", "evidence", "meaningful(1/0)", "over_inference(1/0)"])
        for r in mem.relations():
            w.writerow([r["id"], r["sources"], r["relation"], r["hypothesis"], r["evidence"], "", ""])
    print("평가표:", *(P["root"] / f for f in ("eval_activities.csv", "eval_context.csv", "eval_cross.csv")), sep="\n  ")


def cmd_stats(a) -> None:
    P = paths(a.run)
    agg = defaultdict(lambda: [0, 0.0, 0])
    models = Counter()
    for line in P["calls"].open(encoding="utf-8"):
        r = json.loads(line)
        k = r["tag"].split(":")[0] + ":" + (r["tag"].split(":")[1].split("-")[0] if r["tag"].startswith(("candidates", "execute")) else "")
        agg[k][0] += 1
        agg[k][1] += r.get("cost_usd") or 0
        agg[k][2] += r.get("duration_ms") or 0
        models[r.get("model")] += 1
    for k, (n, c, ms) in sorted(agg.items()):
        print(f"{k:16s} 호출 {n:3d}  비용 ${c:.3f}  시간 {ms / 1000:.0f}s")
    print("모델:", dict(models))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["extract", "crosscontext", "activities", "feedback", "evalsheets", "stats"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--run", default="main")
    ap.add_argument("--samples", default="samples")
    ap.add_argument("--stage", type=int, default=0)
    ap.add_argument("--condition", choices=["A", "B", "C", "P"])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--continuity", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
