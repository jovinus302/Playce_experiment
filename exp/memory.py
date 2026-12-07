"""설계 4장 + 리뷰 3.3·3.5: SQLite 구조화 메모리.

User Context Memory (memory_item·memory_evidence), 교차 맥락 관계(context_relation),
Agent Activity Memory(activity), User Feedback(memory_evidence 의 relation='feedback') 을 테이블로 나눈다.
에이전트 활동 결과는 memory_item 의 근거로 절대 쓰지 않는다(리뷰 3.5).

strength 계산(가정, 정교한 점수 대신 근거 구분만):
  e = 서로 다른 이벤트(event_id) 수, s = 서로 다른 소스 수
  base = 1 - 0.5^e                      # 같은 이벤트의 사진 여러 장은 1번으로 센다(리뷰 3.3 Independence)
  + 0.1 * (s - 1)                        # 갤러리·메모·스크랩에 걸쳐 나오면 가산(Diversity)
  + 0.1 if 메모·스크린샷 근거가 있으면     # 일부러 적거나 저장한 것(Intentionality, 가정)
  user_stated 가 있으면 최소 0.6          # 메모·스크린샷에 직접 쓴 것
  교차 맥락 가설은 피드백 전까지 최대 0.7 # 추론이 사실로 굳지 않게
  피드백 correct 면 최소 0.9, wrong 이면 status=contradicted (Explicit Feedback)
  Recency 는 last_seen 만 기록하고 점수에는 넣지 않는다(3일 실험이라 감쇠가 의미 없다고 가정).
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from schemas import INTENTIONAL_SOURCES

DDL = """
CREATE TABLE IF NOT EXISTS context (id TEXT PRIMARY KEY, stage INTEGER, source TEXT, event_id TEXT, record TEXT);
CREATE TABLE IF NOT EXISTS memory_item (
  id TEXT PRIMARY KEY, type TEXT, value TEXT, origin TEXT, strength REAL,
  support_count INTEGER, independent_events INTEGER, source_count INTEGER, has_user_stated INTEGER,
  first_seen TEXT, last_seen TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS memory_evidence (
  memory_id TEXT, context_id TEXT, claim_index INTEGER, relation TEXT, kind TEXT,
  source TEXT, event_id TEXT, note TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS memory_history (memory_id TEXT, ts TEXT, change TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS context_relation (
  id TEXT PRIMARY KEY, stage INTEGER, context_refs TEXT, sources TEXT, relation TEXT,
  hypothesis TEXT, confidence REAL, evidence TEXT, memory_id TEXT);
CREATE TABLE IF NOT EXISTS activity (id TEXT PRIMARY KEY, condition TEXT, stage INTEGER, record TEXT);
CREATE TABLE IF NOT EXISTS snapshot (stage INTEGER PRIMARY KEY, items TEXT);
"""
ITEM_COLS = ["id", "type", "value", "origin", "strength", "support_count", "independent_events", "source_count",
             "has_user_stated", "first_seen", "last_seen", "status"]


class Memory:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(DDL)

    # ---------- 읽기 ----------
    def items(self) -> list[dict]:
        q = f"SELECT {','.join(ITEM_COLS)} FROM memory_item ORDER BY strength DESC, last_seen DESC"
        return [dict(zip(ITEM_COLS, r)) for r in self.db.execute(q)]

    def contexts(self, max_stage: int) -> list[dict]:
        return [json.loads(r[0]) for r in self.db.execute("SELECT record FROM context WHERE stage<=? ORDER BY rowid", (max_stage,))]

    def relations(self) -> list[dict]:
        cols = ["id", "stage", "context_refs", "sources", "relation", "hypothesis", "confidence", "evidence", "memory_id"]
        return [dict(zip(cols, r)) for r in self.db.execute(f"SELECT {','.join(cols)} FROM context_relation")]

    def activities(self, condition: str) -> list[dict]:
        return [json.loads(r[0]) for r in self.db.execute("SELECT record FROM activity WHERE condition=? ORDER BY rowid", (condition,))]

    # ---------- 쓰기 ----------
    def add_context(self, rec: dict, stage: int) -> None:
        self.db.execute("INSERT OR REPLACE INTO context VALUES (?,?,?,?,?)",
                        (rec["id"], stage, rec["source"], rec["event_id"], json.dumps(rec, ensure_ascii=False)))
        self.db.commit()

    def _log(self, mid: str, change: str, reason: str) -> None:
        self.db.execute("INSERT INTO memory_history VALUES (?,?,?,?)", (mid, time.strftime("%Y-%m-%dT%H:%M:%S"), change, reason))

    def _new_item(self, typ: str, value: str, origin: str, ts: str) -> str:
        mid = f"mem_{self.db.execute('SELECT COUNT(*) FROM memory_item').fetchone()[0] + 1}"
        self.db.execute("INSERT INTO memory_item VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (mid, typ, value, origin, 0, 0, 0, 0, 0, ts, ts, "active"))
        self._log(mid, f"new '{value}'", origin)
        return mid

    def _evidence(self, mid, ctx_id, idx, relation, kind, source, event_id, note, ts) -> None:
        self.db.execute("INSERT INTO memory_evidence VALUES (?,?,?,?,?,?,?,?,?)",
                        (mid, ctx_id, idx, relation, kind, source, event_id, note, ts))

    def recompute(self, mid: str) -> None:
        rows = self.db.execute("SELECT relation, kind, source, event_id, ts FROM memory_evidence WHERE memory_id=?", (mid,)).fetchall()
        support = [r for r in rows if r[0] in ("new", "reinforce", "cross")]
        events = {r[3] for r in support}
        sources = {r[2] for r in support}
        stated = any(r[1] == "user_stated" for r in support)
        fb = [r[0] for r in rows if r[0] in ("correct", "wrong")]
        origin, status = self.db.execute("SELECT origin, status FROM memory_item WHERE id=?", (mid,)).fetchone()
        st = (1 - 0.5 ** len(events)) + 0.1 * max(0, len(sources) - 1)
        if sources & INTENTIONAL_SOURCES:
            st += 0.1
        if stated:
            st = max(st, 0.6)
        if origin == "cross_context" and "correct" not in fb:
            st = min(st, 0.7)
        if fb and fb[-1] == "correct":
            st = max(st, 0.9)
        last = max([r[4] for r in support] or [None], key=lambda x: x or "")
        self.db.execute("UPDATE memory_item SET strength=?, support_count=?, independent_events=?, source_count=?, "
                        "has_user_stated=?, last_seen=COALESCE(?, last_seen) WHERE id=?",
                        (round(min(st, 1.0), 3), len(support), len(events), len(sources), int(stated), last, mid))

    def apply(self, rec: dict, decisions: list[dict]) -> list[str]:
        """claim별 new/reinforce/contradict/ignore 판단을 적용. 적용 못 한 판단은 문제 목록으로 돌려준다."""
        problems, ts = [], rec["timestamp"]
        known = {i["id"]: i for i in self.items()}
        touched = set()
        for d in decisions:
            i = d.get("claim_index")
            if not isinstance(i, int) or not 0 <= i < len(rec["claims"]):
                problems.append(f"{rec['id']}: 잘못된 claim_index {i}")
                continue
            c, act, tid = rec["claims"][i], d["action"], d.get("target_id")
            if act in ("reinforce", "contradict") and tid not in known:
                problems.append(f"{rec['id']}#{i}: {act} 대상 {tid} 없음 → new 로 처리")
                act = "new"
            if act == "ignore":
                continue
            if act == "new":
                mid = self._new_item(c["type"], d.get("value") or c["value"], "claim", ts)
                known[mid] = {"id": mid}
            else:
                mid = tid
            if act == "contradict":  # 지우지 않고 상태와 이력만 남긴다
                self.db.execute("UPDATE memory_item SET status='contradicted' WHERE id=?", (mid,))
                self._log(mid, "status→contradicted", f"{rec['id']}#{i} {c['value']}: {d.get('reason', '')}")
            self._evidence(mid, rec["id"], i, act, c["kind"], rec["source"], rec["event_id"], d.get("reason", ""), ts)
            touched.add(mid)
        for mid in touched:
            self.recompute(mid)
        self.db.commit()
        return problems

    def add_relations(self, stage: int, relations: list[dict], ctx_index: dict) -> list[str]:
        """교차 맥락 가설을 memory_item(origin=cross_context)으로 넣고, 관계는 따로 남긴다."""
        problems = []
        n0 = self.db.execute("SELECT COUNT(*) FROM context_relation").fetchone()[0]
        for k, r in enumerate(relations, 1):
            refs = [x for x in r["context_refs"] if x in ctx_index]
            if len(refs) < 2:
                problems.append(f"교차 관계 '{r['hypothesis']}': 실제 레코드 참조가 2개 미만 {r['context_refs']}")
                continue
            sources = sorted({ctx_index[x]["source"] for x in refs})
            ts = max(ctx_index[x]["timestamp"] for x in refs)
            mid = self._new_item(r["hypothesis_type"], r["hypothesis"], "cross_context", ts)
            for x in refs:
                self._evidence(mid, x, -1, "cross", "inferred", ctx_index[x]["source"], ctx_index[x]["event_id"], r["relation"], ts)
            self.recompute(mid)
            self.db.execute("INSERT INTO context_relation VALUES (?,?,?,?,?,?,?,?,?)",
                            (f"rel_{n0 + k}", stage, json.dumps(refs), json.dumps(sources), r["relation"], r["hypothesis"],
                             r["confidence"], r["evidence"], mid))
        self.db.commit()
        return problems

    def add_activity(self, rec: dict) -> None:
        self.db.execute("INSERT INTO activity VALUES (?,?,?,?)", (rec["activity_id"], rec["condition"], rec["stage"],
                                                                 json.dumps(rec, ensure_ascii=False)))
        self.db.commit()

    def feedback(self, memory_id: str, verdict: str, note: str = "") -> None:
        """설계 6장 Stage 3 / 리뷰 T11: 실험자가 correct·wrong 표시."""
        ts = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._evidence(memory_id, "user_feedback", -1, verdict, "feedback", "user", "feedback", note, ts)
        if verdict == "wrong":
            self.db.execute("UPDATE memory_item SET status='contradicted' WHERE id=?", (memory_id,))
        self._log(memory_id, f"feedback {verdict}", note)
        self.recompute(memory_id)
        self.db.commit()

    def snapshot(self, stage: int, out_dir: Path) -> Path:
        data = {"stage": stage, "items": self.items(), "relations": self.relations()}
        self.db.execute("INSERT OR REPLACE INTO snapshot VALUES (?,?)", (stage, json.dumps(data, ensure_ascii=False)))
        self.db.commit()
        out_dir.mkdir(parents=True, exist_ok=True)
        f = out_dir / f"stage{stage}.json"
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        return f
