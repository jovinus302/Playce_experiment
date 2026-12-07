"""모델을 부르지 않고 파이프라인 전체를 합성 데이터로 돌려 본다(가짜 llm.call).
사용: python -I tests/test_offline.py   (임시 폴더에서 실행, 저장소에 아무것도 남기지 않음)
"""
import json
import os
import shutil
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "exp"))
from PIL import Image  # noqa: E402

import llm  # noqa: E402
import prepare  # noqa: E402
import run  # noqa: E402

work = Path(tempfile.mkdtemp())
os.chdir(work)
src = work / "src"
src.mkdir()
for i, c in enumerate(["red", "green", "blue"]):
    Image.new("RGB", (3000, 2000), c).save(src / f"g{i}.jpg")
Image.new("RGB", (1080, 2400), "gray").save(src / "Screenshot_1.png")
(src / "memo.txt").write_text("주말에 러닝 10km 하고 싶다", "utf-8")
(src / "manifest.csv").write_text(
    "id,source,file,captured_at,note\n"
    f"g01,gallery,{src / 'g0.jpg'},2026-11-01T09:00:00+09:00,a\n"
    f"g02,gallery,{src / 'g1.jpg'},2026-11-01T09:30:00+09:00,b\n"  # g01 과 같은 이벤트
    f"g03,gallery,{src / 'g2.jpg'},2026-11-20T09:00:00+09:00,c\n"
    f"n01,note,{src / 'memo.txt'},2026-11-21T09:00:00+09:00,d\n"
    f"s01,scrap,{src / 'Screenshot_1.png'},2026-11-22T09:00:00+09:00,e\n", "utf-8-sig")
prepare.prepare(str(src / "manifest.csv"), "samples")
items = json.loads(Path("samples/manifest.resolved.json").read_text("utf-8"))
ev = {x["id"]: x["event_id"] for x in items}
assert ev["g01"] == ev["g02"] != ev["g03"], ev
assert Image.open("samples/items/g01.jpg").getexif() == {} and max(Image.open("samples/items/g01.jpg").size) == 1600

calls = []


def fake(blocks, schema, *, log, tag, tools="", timeout=0):
    calls.append((tag, tools))
    kind = tag.split(":")[0]
    if kind == "extract":
        sid = tag.split(":")[1]
        claims = [{"kind": "observed", "type": "experience", "value": "러닝", "confidence": 0.9, "evidence": "x"},
                  {"kind": "user_stated", "type": "intent", "value": "10km 도전", "confidence": 0.9, "evidence": "메모"}]
        out = {"summary": sid, "claims": claims}
    elif kind == "update":
        out = {"decisions": [{"claim_index": 0, "action": "reinforce" if calls_count("update") > 1 else "new", "target_id": "mem_1", "value": "러닝", "reason": "r"},
                             {"claim_index": 1, "action": "new", "value": "10km 도전", "reason": "r"}]}
    elif kind == "cross":
        out = {"relations": [
            {"context_refs": ["ctx_gallery_g03", "ctx_note_n01"], "relation": "사진과 메모", "hypothesis_type": "intent",
             "hypothesis": "대회 준비", "confidence": 0.6, "evidence": "e", "memory_refs": ["mem_1"]},
            {"context_refs": ["ctx_gallery_g01", "ctx_gallery_g02"], "relation": "같은 날", "hypothesis_type": "interest",
             "hypothesis": "아침 운동", "confidence": 0.6, "evidence": "e", "memory_refs": []}]}
    elif kind == "candidates":
        out = {"candidates": [{"activity_type": "explore", "capability": "context_extension", "goal": f"goal{i}", "grounding": ["mem_1"],
                               "previous_activity_refs": [], "why_now": "w", "relevance": 3, "novelty": i % 5 + 1, "feasibility": 3} for i in range(5)]}
    else:
        out = {"activity_type": "explore", "capability": "context_extension", "goal": "g", "result": "r", "grounding": ["mem_1"],
               "previous_activity_refs": ["act_P_001"] if "cont" in tag else [], "external_sources": [], "why_now": "w",
               "follow_up_candidates": ["f"], "used_web": False}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"tag": tag, "cost_usd": 0.01, "duration_ms": 10, "model": "fake"}) + "\n")
    return {"structured": out, "model": "fake"}


def calls_count(k):
    return sum(1 for t, _ in calls if t.startswith(k))


llm.call = fake
run.llm.call = fake
A = lambda **kw: Namespace(**{"run": "t", "samples": "samples", "stage": 0, "condition": None, "runs": 2, "continuity": False, "file": None, "workers": 2, **kw})  # noqa: E731
Path("runs/t").mkdir(parents=True)
run.cmd_extract(A(stage=1))
run.cmd_crosscontext(A(stage=1))
run.cmd_extract(A(stage=2))
run.cmd_crosscontext(A(stage=2))
run.B_MAX_IMAGES = 2  # B 시트 묶기 경로도 확인
for cond, st in [("A", 0), ("B", 2), ("C", 2), ("P", 2)]:
    run.cmd_activities(A(condition=cond, stage=st))
run.cmd_activities(A(condition="P", stage=2, continuity=True, runs=1))
Path("fb.csv").write_text("memory_id,verdict,note\nmem_1,correct,\nmem_3,wrong,아님\n", "utf-8")
run.cmd_feedback(A(file="fb.csv"))
run.cmd_evalsheets(A())
run.cmd_stats(A())

snap = json.loads(Path("runs/t/snapshots/stage3.json").read_text("utf-8"))
m = {x["id"]: x for x in snap["items"]}
print(json.dumps(snap["items"], ensure_ascii=False, indent=0))
assert m["mem_1"]["support_count"] == 5 and m["mem_1"]["independent_events"] == 4, m["mem_1"]  # g01·g02 는 한 이벤트
assert m["mem_1"]["source_count"] == 3 and m["mem_1"]["strength"] >= 0.9
assert any(x["origin"] == "cross_context" for x in snap["items"])
assert len(snap["relations"]) == 2  # stage1·2 각 1개, 같은 이벤트끼리 이은 관계는 빠짐
assert m["mem_3"]["status"] == "contradicted"
errors = Path("runs/t/errors.md").read_text("utf-8")
assert "user_stated→inferred" in errors and "한 이벤트 안에서만" in errors, errors
b_calls = [t for t in calls if t[0].startswith("execute")]
assert all(t[1] == "WebSearch" for t in b_calls)
acts = list(csv_rows := __import__("csv").DictReader(open("runs/t/activities.csv", encoding="utf-8-sig")))
assert {r["condition"] for r in acts} == {"A", "B", "C", "P"} and len(acts) == 9
print("OK", work)
os.chdir(ROOT)
shutil.rmtree(work, ignore_errors=True)
