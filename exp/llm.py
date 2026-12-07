"""claude CLI(-p) 호출 래퍼. 세 조건 모두 이 함수 하나로 같은 모델·같은 설정을 쓴다.

- 입력: stream-json 한 줄(user 메시지). 텍스트 블록과 이미지 블록(base64 JPEG)을 섞어 보낸다.
- 출력: --json-schema 로 구조화 출력. result 이벤트의 structured_output 을 돌려준다.
- 격리: 빈 임시 폴더에서 실행, 시스템 프롬프트 교체, MCP·세션 저장 끔, 도구는 기본 없음.
- 기록: 호출마다 calls.jsonl 에 프롬프트(이미지는 파일 경로로 대체)·응답·모델·비용을 남긴다.
- dry-run: 실제로 보내지 않고 무엇을 어디로 보낼지만 출력한다.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

MODEL = os.environ.get("PLAYCE_EXP_MODEL", "opus")  # 가정: 세 조건 모두 같은 별칭. 실제 모델 id는 응답에서 기록
DRY_RUN = os.environ.get("PLAYCE_EXP_DRY_RUN") == "1"
SYSTEM = (
    "너는 Playce 실험용 에이전트다. 주어진 지시와 스키마만 따르고, 한국어로 답한다. "
    "사람의 이름이나 얼굴 특징은 적지 않고 '동행 2명'처럼 수와 관계로만 적는다."
)


class LLMError(RuntimeError):
    pass


def text(t: str) -> dict:
    return {"type": "text", "text": t}


def image(path: str | Path) -> dict:
    """samples/ 에 준비된(축소·메타데이터 제거된) JPEG만 넣는다."""
    p = Path(path)
    data = base64.b64encode(p.read_bytes()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}, "_path": str(p)}


def _strip(blocks: list[dict]) -> list[dict]:
    out = []
    for b in blocks:
        if b["type"] == "image":
            out.append({"type": "image", "path": b.get("_path"), "bytes": len(b["source"]["data"]) * 3 // 4})
        else:
            out.append(b)
    return out


def call(blocks: list[dict], schema: dict, *, log: Path, tag: str, tools: str = "", timeout: int = 900) -> dict:
    record = {"tag": tag, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_alias": MODEL, "tools": tools, "prompt": _strip(blocks)}
    if DRY_RUN:
        imgs = [b for b in record["prompt"] if b["type"] == "image"]
        chars = sum(len(b.get("text", "")) for b in record["prompt"])
        print(f"[dry-run] {tag}: 이미지 {len(imgs)}장({sum(b['bytes'] for b in imgs)//1024}KB), 텍스트 {chars}자 → claude CLI(Anthropic, 로그인 계정), 도구={tools or '없음'}")
        for b in imgs:
            print(f"           - {b['path']}")
        return {"structured": None, "dry_run": True}

    msg = {"type": "user", "message": {"role": "user", "content": [{k: v for k, v in b.items() if k != "_path"} for b in blocks]}}
    exe = shutil.which("claude") or "claude"
    cmd = [
        exe, "-p",
        "--input-format", "stream-json",
        "--output-format", "stream-json", "--verbose",
        "--model", MODEL,
        "--system-prompt", SYSTEM,
        "--tools", tools,
        *(["--allowedTools", tools] if tools else []),  # -p 에서 권한 질문 없이 쓰도록 연 도구만 허용
        "--strict-mcp-config",
        "--no-session-persistence",
        "--json-schema", json.dumps(schema, ensure_ascii=False),
    ]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cwd:  # 저장소·홈의 지침 파일이 섞이지 않게 빈 폴더에서 실행
        p = subprocess.run(cmd, input=json.dumps(msg, ensure_ascii=False) + "\n", capture_output=True,
                           text=True, encoding="utf-8", timeout=timeout, cwd=cwd)
    result, model_id = None, None
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            model_id = ev.get("model")
        if ev.get("type") == "result":
            result = ev
    record.update({
        "model": model_id,
        "exit": p.returncode,
        "is_error": (result or {}).get("is_error", True),
        "structured": (result or {}).get("structured_output"),
        "result_text": (result or {}).get("result"),
        "cost_usd": (result or {}).get("total_cost_usd"),
        "duration_ms": (result or {}).get("duration_ms"),
        "stderr": p.stderr[-1000:] if p.stderr else "",
    })
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    if record["is_error"] or record["structured"] is None:
        raise LLMError(f"{tag}: {record['result_text'] or record['stderr'] or 'no result'}")
    return record
