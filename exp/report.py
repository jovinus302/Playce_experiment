"""실험 결과를 HTML 한 파일로 만든다. 개인 데이터가 들어가므로 결과 파일은 저장소에 커밋하지 않는다(reports/ 는 .gitignore).
사용: python -I exp/report.py [run 이름] [출력 경로]
- 관찰 메모: samples/report_notes.html 이 있으면 '관찰' 절에 그대로 넣는다(실험자가 쓰는 해석, 로컬 전용).
- 이미지: 교차 맥락 근거 항목 중 선별 단계에서 '다른 사람 얼굴 없음'으로 분류된 것만 작은 썸네일로 넣는다.
"""
from __future__ import annotations

import base64
import csv
import html
import io
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from PIL import Image

RUN = sys.argv[1] if len(sys.argv) > 1 else "main"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("reports") / f"report_{RUN}.html"
R = Path("runs") / RUN
S = Path("samples")
e = html.escape


def jl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8")] if p.exists() else []


items = {x["id"]: x for x in json.loads((S / "manifest.resolved.json").read_text("utf-8"))}
pick = json.loads((S / "pick_rationale.json").read_text("utf-8")) if (S / "pick_rationale.json").exists() else {}
ctx = jl(R / "context.jsonl")
calls = jl(R / "calls.jsonl")
# 분기한 run(fork_run)이면 Stage 1까지의 호출 비용은 원래 run 에 있다: BASE_RUN 환경변수로 합친다
import os  # noqa: E402
BASE = os.environ.get("BASE_RUN")
if BASE:
    s1 = {x["id"] for x in items.values() if str(x.get("stage")) == "1"}
    seen = set()
    for c in jl(Path("runs") / BASE / "calls.jsonl"):
        t = c["tag"]
        keep = t.startswith("extract:") or t == "cross:s1" or (t.startswith("update:") and t.split(":")[1] in s1)
        if keep and t not in seen:
            seen.add(t)
            calls.append(c)
db = sqlite3.connect(R / "memory.db")
acts = list(csv.DictReader(open(R / "activities.csv", encoding="utf-8-sig"))) if (R / "activities.csv").exists() else []
done = (R / "DONE").exists()

# 선별 단계의 얼굴 판정 → 썸네일 허용 여부
face = {}
tri = S / "triage"
if (tri / "triage.jsonl").exists():
    for s in jl(tri / "triage.jsonl"):
        for c in s["cells"]:
            face[f"{s['sheet']}-{c['n']}"] = c["others_face"] or c["private_info"]
rev = {v: k for k, v in pick.get("map", {}).items()}


def thumb(sid: str) -> str:
    it = items.get(sid)
    if not it or face.get(rev.get(sid, ""), True):
        return ""
    with Image.open(it["item"]) as im:
        im = im.convert("RGB")
        im.thumbnail((200, 200))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=70)
    return f'<img src="data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}" alt="{e(sid)}">'


# ---------- 숫자 ----------
n_items = len(items)
by_src = Counter(x["source"] for x in items.values())
stage_n = Counter(str(x.get("stage")) for x in items.values())
applied = db.execute("SELECT stage, COUNT(*) FROM context GROUP BY stage").fetchall()
kinds = Counter((r["source"], c["kind"]) for r in ctx for c in r["claims"])
mem_n, contra, cross_n = db.execute("SELECT COUNT(*), SUM(status='contradicted'), SUM(origin='cross_context') FROM memory_item").fetchone()
multi = db.execute("SELECT COUNT(*) FROM memory_item WHERE support_count>1").fetchone()[0]
multi_src = db.execute("SELECT COUNT(*) FROM memory_item WHERE source_count>1").fetchone()[0]
dup_ev = db.execute("SELECT COUNT(*) FROM memory_item WHERE support_count>independent_events").fetchone()[0]
saturated = db.execute("SELECT COUNT(*) FROM memory_item WHERE strength>=0.99").fetchone()[0]
types = dict(db.execute("SELECT type, COUNT(*) FROM memory_item GROUP BY type").fetchall())
rels = db.execute("SELECT id, stage, context_refs, sources, relation, hypothesis, confidence, evidence FROM context_relation").fetchall()
cost = defaultdict(lambda: [0, 0.0, 0])
for c in calls:
    k = c["tag"].split(":")[0]
    cost[k][0] += 1
    cost[k][1] += c.get("cost_usd") or 0
    cost[k][2] += c.get("duration_ms") or 0
tri_calls = jl(tri / "calls.jsonl")
for c in tri_calls:
    cost["triage"][0] += 1
    cost["triage"][1] += c.get("cost_usd") or 0
    cost["triage"][2] += c.get("duration_ms") or 0
models = Counter(c.get("model") for c in calls)

# 메모리 성장: update 순서대로 memory_item 수
growth = []
first = {r[0]: r[1] for r in db.execute("SELECT memory_id, MIN(rowid) FROM memory_evidence GROUP BY memory_id")}
ev_rows = db.execute("SELECT rowid, context_id FROM memory_evidence WHERE relation IN ('new','reinforce','contradict') ORDER BY rowid").fetchall()
seen_ctx, firsts = [], sorted(first.values())
for rowid, cid in ev_rows:
    if not seen_ctx or seen_ctx[-1][0] != cid:
        seen_ctx.append([cid, rowid])
    else:
        seen_ctx[-1][1] = rowid
import bisect  # noqa: E402
growth = [bisect.bisect_right(firsts, last) for _, last in seen_ctx]


def svg_line(vals: list[int], w=640, h=180) -> str:
    if not vals:
        return ""
    mx = max(vals)
    pts = " ".join(f"{i / max(1, len(vals) - 1) * (w - 40) + 30:.1f},{h - 20 - v / mx * (h - 40):.1f}" for i, v in enumerate(vals))
    s1 = sum(1 for x in items.values() if str(x.get("stage")) == "1")
    xs = s1 / max(1, len(vals) - 1) * (w - 40) + 30
    return (f'<svg viewBox="0 0 {w} {h}" class="chart"><polyline points="{pts}" fill="none" stroke="var(--accent)" stroke-width="2"/>'
            f'<line x1="{xs:.1f}" y1="10" x2="{xs:.1f}" y2="{h - 20}" stroke="var(--muted)" stroke-dasharray="4 4"/>'
            f'<text x="{xs + 4:.1f}" y="22" class="ax">Stage 2 시작</text>'
            f'<text x="30" y="{h - 4}" class="ax">먹인 순서 →</text><text x="{w - 10}" y="22" text-anchor="end" class="ax">메모리 항목 {mx}개</text></svg>')


def top_items(n=20, where="1=1"):
    q = (f"SELECT id,type,value,origin,strength,support_count,independent_events,source_count,has_user_stated,status "
         f"FROM memory_item WHERE {where} ORDER BY independent_events DESC, source_count DESC, strength DESC LIMIT {n}")
    return db.execute(q).fetchall()


def snap_top(stage: int, n=12):
    f = R / "snapshots" / f"stage{stage}.json"
    if not f.exists():
        return []
    d = json.loads(f.read_text("utf-8"))
    its = d["items"] if isinstance(d, dict) else d
    return sorted(its, key=lambda m: (-m.get("independent_events", m.get("support_count", 0)), -m.get("source_count", 0)))[:n]


def table(head, rows, cls=""):
    h = "".join(f"<th>{e(str(x))}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


# ---------- 본문 ----------
status = "최종" if done else "중간 (실행 중)"
nf = next((f for f in (S / f"report_notes_{RUN}.html", S / "report_notes.html") if f.exists()), None)
notes = nf.read_text("utf-8") if nf else "<p class='muted'>관찰 메모 없음</p>"

sec_data = table(["항목", "값"], [
    ["원본", "Google 포토 Takeout 2026년 (이미지 6,746, 스크린샷 462, 메모 없음)"],
    ["선별", f"썸네일 시트 67장으로 1,053장(사진 593, 스크린샷 460)을 모델이 분류한 뒤 사진·스크린샷 각 100개 선택"],
    ["표본", f"{n_items}개 (갤러리 {by_src['gallery']}, 스크린샷 {by_src['scrap']}) · Stage 1(1~6월) {stage_n['1']}개, Stage 2(7~12월) {stage_n['2']}개"],
    ["먹인 것", " · ".join(f"Stage {s}: {n}개" for s, n in applied) or "-"],
    ["모델", ", ".join(f"{m} ({n}회)" for m, n in models.items())],
])
themes = "".join(f"<li><b>{e(t['theme'])}</b>: {e(t['why'])}</li>" for t in pick.get("themes", []))

kind_rows = []
for src in ("gallery", "scrap"):
    tot = sum(v for (s, _), v in kinds.items() if s == src)
    kind_rows.append([{"gallery": "갤러리", "scrap": "스크린샷"}[src]] + [f"{kinds[(src, k)]} ({kinds[(src, k)] / max(1, tot):.0%})" for k in ("observed", "user_stated", "inferred")])
n_ctx = max(1, len(ctx))
sec_extract = table(["소스", "observed", "user_stated", "inferred"], kind_rows) + \
    f"<p>레코드 {len(ctx)}개, claim {sum(kinds.values())}개 (레코드당 {sum(kinds.values()) / n_ctx:.1f}개)</p>"
samples_html = ""
for r in [x for x in ctx if x["source"] == "gallery"][:2] + [x for x in ctx if x["source"] == "scrap"][:2]:
    cl = "".join(f"<li><span class='tag {c['kind']}'>{c['kind']}</span> <b>{e(c['type'])}</b> {e(c['value'])} <span class='muted'>({c['confidence']}) {e(c['evidence'])}</span></li>" for c in r["claims"])
    samples_html += f"<div class='card'><div class='cardhead'>{thumb(r['sample_ref'])}<div><b>{e(r['sample_ref'])}</b> · {e(r['timestamp'][:10])}<br>{e(r['summary'])}</div></div><ul>{cl}</ul></div>"

mem_rows = [[e(i[0]), e(i[1]), e(i[2]), "교차" if i[3] == "cross_context" else "claim", f"{i[4]:.2f}", i[5], i[6], i[7], "✓" if i[8] else "", e(i[9])] for i in top_items(25)]
sec_mem = (table(["지표", "값"], [
    ["메모리 항목", f"{mem_n}개 (레코드 {len(ctx)}개 대비 {mem_n / n_ctx:.1f}배)"],
    ["두 번 이상 지지된 항목", f"{multi}개 ({multi / max(1, mem_n):.0%})"],
    ["두 소스 이상에서 지지된 항목", f"{multi_src}개"],
    ["같은 이벤트 중복이 걸러진 항목", f"{dup_ev}개 (지지 수 > 독립 이벤트 수)"],
    ["강도 1.0에 도달한 항목", f"{saturated}개"],
    ["상충(contradicted)", f"{contra or 0}개"],
    ["교차 맥락 가설", f"{cross_n or 0}개"],
    ["유형", ", ".join(f"{k} {v}" for k, v in types.items())],
]) + svg_line(growth) + "<h3>독립 근거가 많은 항목 상위 25</h3>" +
    table(["id", "유형", "값", "출처", "강도", "지지", "독립 이벤트", "소스 수", "진술", "상태"], mem_rows, "small"))

snap_html = ""
for st in (1, 2):
    tops = snap_top(st)
    if tops:
        snap_html += f"<div><h3>Stage {st} 스냅숏 상위</h3><ol>" + "".join(
            f"<li>{e(m['value'])} <span class='muted'>({m['type']}, 독립 {m.get('independent_events', '-')}, 소스 {m.get('source_count', '-')})</span></li>" for m in tops) + "</ol></div>"

rel_html = ""
for rid, st, refs, srcs, rel, hyp, conf, ev in rels:
    refs = json.loads(refs)
    ths = "".join(thumb(x.split("_")[-1]) for x in refs[:4])
    rel_html += (f"<div class='card'><div class='cardhead'><span class='pill'>Stage {st}</span> <b>{e(hyp)}</b> "
                 f"<span class='muted'>신뢰도 {conf} · {e(', '.join(json.loads(srcs)))}</span></div>"
                 f"<p>{e(rel)}</p><p class='muted'>근거: {e(ev)}</p><div class='thumbs'>{ths}</div>"
                 f"<p class='muted small'>{e(' · '.join(refs))}</p></div>")

COND = {"A": "A 개인화 없음", "B": "B 원본 일괄", "C": "C 구조화 일괄", "P": "P 순차 누적"}
act_html = ""
if acts:
    summary = []
    for key in sorted({(a["condition"], a["stage"], a["continuity"]) for a in acts}):
        rs = [a for a in acts if (a["condition"], a["stage"], a["continuity"]) == key]
        summary.append([COND[key[0]] + (" + 연속성" if key[2] == "True" else ""), key[1], len(rs),
                        f"{sum(a['personalized'] == 'True' for a in rs)}/{len(rs)}",
                        f"{sum(a['used_web'] == 'True' for a in rs)}/{len(rs)}",
                        f"{sum(len(a['grounding'].split()) for a in rs) / len(rs):.1f}",
                        ", ".join(sorted({a['capability'] for a in rs}))])
    act_html = table(["조건", "Stage", "활동 수", "근거 있음", "웹 사용", "평균 근거 수", "capability"], summary)
    for a in acts:
        act_html += (f"<details class='card'><summary><span class='pill'>{e(COND[a['condition']])} · S{a['stage']}"
                     f"{' · 연속성' if a['continuity'] == 'True' else ''}</span> <b>{e(a['goal'])}</b> "
                     f"<span class='muted'>{e(a['activity_type'])}/{e(a['capability'])}</span></summary>"
                     f"<div class='result'>{e(a['result'])}</div>"
                     f"<p class='muted small'>근거 {e(a['grounding'] or '없음')} · 이전 활동 {e(a['previous_activity_refs'] or '-')} · "
                     f"출처 {e(a['external_sources'] or '없음')} · why now: {e(a['why_now'])}</p></details>")
else:
    act_html = "<p class='muted'>아직 활동 단계가 끝나지 않았다.</p>"

cost_rows = [[k, n, f"${c:.2f}", f"{ms / 60000:.0f}분"] for k, (n, c, ms) in sorted(cost.items())]
tot = [sum(v[i] for v in cost.values()) for i in range(3)]
cost_rows.append(["<b>합계</b>", tot[0], f"<b>${tot[1]:.2f}</b>", f"{tot[2] / 60000:.0f}분(호출 시간 합, 병렬 포함)"])
sec_cost = table(["단계", "호출", "CLI 표시 비용", "시간"], cost_rows) + \
    "<p class='muted small'>비용은 claude CLI가 표시한 값이며 구독 로그인 기준 실제 청구액과 다를 수 있다.</p>"

errors = (R / "errors.md").read_text("utf-8").splitlines() if (R / "errors.md").exists() else []
err_html = f"<p>규칙 보정·실패 기록 {len(errors)}건</p><ul class='small'>" + "".join(f"<li>{e(x[2:])}</li>" for x in errors[:15]) + "</ul>"

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1d1b;--muted:#77736b;--line:#e4e0d8;--accent:#2f6f5e;--card:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#161614;--fg:#ecebe6;--muted:#9a968d;--line:#33312c;--accent:#7cc4ad;--card:#1f1e1b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"Pretendard","Apple SD Gothic Neo","Malgun Gothic",sans-serif}
main{max-width:980px;margin:0 auto;padding:40px 24px 80px}h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:48px 0 12px;padding-top:16px;border-top:1px solid var(--line)}
h3{font-size:16px;margin:24px 0 8px}.muted{color:var(--muted)}.small{font-size:13px}
table{border-collapse:collapse;width:100%;margin:8px 0 16px}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{font-weight:600;color:var(--muted);font-size:13px}table.small td{font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:10px 0}
.cardhead{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.cardhead img{width:88px;height:88px;object-fit:cover;border-radius:6px}
.thumbs{display:flex;gap:8px;flex-wrap:wrap}.thumbs img{width:120px;height:120px;object-fit:cover;border-radius:6px}
.pill{display:inline-block;font-size:12px;padding:1px 8px;border-radius:99px;border:1px solid var(--line);color:var(--muted)}
.tag{font-size:11px;padding:0 6px;border-radius:4px;border:1px solid var(--line)}.tag.observed{color:#3a7bd5}.tag.inferred{color:#b7791f}.tag.user_stated{color:#2f855a}
.status{display:inline-block;padding:2px 10px;border-radius:6px;background:var(--accent);color:var(--bg);font-size:13px;font-weight:600}
.chart{width:100%;max-width:640px;height:auto;margin:8px 0}.ax{font-size:11px;fill:var(--muted)}
details summary{cursor:pointer}.result{white-space:pre-wrap;margin:8px 0}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:24px}
@media(max-width:700px){.grid2{grid-template-columns:1fr}}
"""
doc = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Playce 먹이기 전후 비교 실험 리포트</title><style>{CSS}</style></head><body><main>
<p class="muted small">Playce · {datetime.now().strftime('%Y-%m-%d %H:%M')} 생성 · run "{e(RUN)}"</p>
<h1>먹이기 전후 비교 실험 리포트</h1>
<p><span class="status">{status}</span> <span class="muted">전제: Agentic Tamagotchi 정의(확정 아님). ACE·PDE 미사용. 데이터 제공자·평가자 1명(가정).</span></p>

<h2>관찰</h2>{notes}

<h2>1. 데이터와 선별</h2>{sec_data}<h3>선별 단계에서 모델이 잡은 주제</h3><ul>{themes}</ul>
<p class="muted small">주제가 사진·스크린샷 양쪽에 걸치도록 골랐으므로, 아래 교차 맥락 결과 일부는 선별 단계가 만든 것이다.</p>

<h2>2. 추출 (Step 1)</h2>{sec_extract}{samples_html}

<h2>3. 메모리 누적 (Step 3)</h2>{sec_mem}<div class="grid2">{snap_html}</div>

<h2>4. 교차 맥락 이해 (Step 2)</h2><p>서로 다른 이벤트의 레코드를 2개 이상 이은 가설 {len(rels)}개. 썸네일은 다른 사람 얼굴이 없다고 분류된 항목만 넣었다.</p>{rel_html}

<h2>5. 자율 활동 (Step 4)</h2>{act_html}

<h2>6. 비용과 시간</h2>{sec_cost}

<h2>7. 오류와 한계</h2>{err_html}
<ul>
<li>사용자 1명, 조건별 활동 3회. 탐색적 결과이며 일반화하지 않는다.</li>
<li>평가(1~5점)는 아직 하지 않았다. 평가표는 <code>runs/{e(RUN)}/eval_*.csv</code>에 조건을 가려 만든다.</li>
<li>B 조건은 원본 200개를 한 요청에 넣을 수 없어 3x3 시트로 묶었다. 원본 그대로가 아니라 축소된 원본이다.</li>
<li>강도 공식, 이벤트 묶기 기준(3시간·1km), Stage 나누기(상·하반기)는 가정이다.</li>
<li>기술축·리뷰 반영 상태·버린 안: 저장소 <code>docs/tech-axis.md</code></li>
</ul>
</main></body></html>"""
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(doc, "utf-8")
print(OUT.resolve())
