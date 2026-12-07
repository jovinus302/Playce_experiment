"""기존 run 의 Stage N 까지 상태만 남겨 새 run 을 만든다(이후 Stage 는 다시 돌린다).
12/7: 첫 실행(main)이 멈춘 줄 알고 이어 돌렸는데 원래 실행이 살아 있어 Stage 2 업데이트 57건이 두 번 적용됐다.
Stage 1 상태는 깨끗하므로, Stage 1까지 남긴 main2 를 만들어 Stage 2부터 다시 돌린다.
사용: python -I tools/fork_run.py main main2 1
"""
import json
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "exp"))
from memory import Memory  # noqa: E402

src, dst, keep = Path("runs") / sys.argv[1], Path("runs") / sys.argv[2], int(sys.argv[3])
if dst.exists():
    sys.exit(f"{dst} 이미 있음")
dst.mkdir(parents=True)
shutil.copy(src / "memory.db", dst / "memory.db")
shutil.copy(src / "context.jsonl", dst / "context.jsonl")  # 추출 캐시(이미지 추출 결과)는 그대로 재사용
(dst / "snapshots").mkdir()
for st in range(keep + 1):
    shutil.copy(src / "snapshots" / f"stage{st}.json", dst / "snapshots" / f"stage{st}.json")

db = sqlite3.connect(dst / "memory.db")
late = {r[0] for r in db.execute("SELECT id FROM context WHERE stage>?", (keep,))}
db.execute("DELETE FROM context WHERE stage>?", (keep,))
ph = ",".join("?" * len(late))
db.execute(f"DELETE FROM memory_evidence WHERE context_id IN ({ph})", tuple(late))
rels = db.execute("SELECT memory_id FROM context_relation WHERE stage>?", (keep,)).fetchall()
db.execute("DELETE FROM context_relation WHERE stage>?", (keep,))
for (mid,) in rels:
    db.execute("DELETE FROM memory_evidence WHERE memory_id=?", (mid,))
db.execute("DELETE FROM memory_item WHERE id NOT IN (SELECT DISTINCT memory_id FROM memory_evidence)")
db.execute("DELETE FROM activity")
db.execute("DELETE FROM snapshot WHERE stage>?", (keep,))
# 나중 Stage 에서 바뀐 상태(contradicted)는 Stage 스냅숏 기준으로 되돌린다
snap = json.loads((dst / "snapshots" / f"stage{keep}.json").read_text("utf-8"))
status = {m["id"]: m["status"] for m in (snap["items"] if isinstance(snap, dict) else snap)}
for mid, st in status.items():
    db.execute("UPDATE memory_item SET status=? WHERE id=?", (st, mid))
db.commit()
db.close()
mem = Memory(dst / "memory.db")
for m in mem.items():
    mem.recompute(m["id"])
mem.db.commit()
now = {m["id"] for m in mem.items()}
print(f"{dst}: Stage ≤{keep} 레코드 {len(mem.contexts(keep))}개, 메모리 {len(now)}개 (스냅숏 {len(status)}개), "
      f"스냅숏과 다른 id {len(now ^ set(status))}개")
