"""claude CLI(-p, stream-json 입력)로 이미지 블록을 보낼 수 있는지 확인한다.
사용자 사진이 아니라 이 스크립트가 만든 합성 이미지만 보낸다.
사용: python -I tools/probe_image_input.py
"""
import base64
import io
import json
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw

img = Image.new("RGB", (400, 240), "white")
d = ImageDraw.Draw(img)
d.ellipse((20, 40, 180, 200), fill="red")
d.rectangle((220, 60, 380, 180), fill="blue")
d.text((230, 200), "PROBE 7319", fill="black")
buf = io.BytesIO()
img.save(buf, format="JPEG", quality=90)
b64 = base64.b64encode(buf.getvalue()).decode()

msg = {
    "type": "user",
    "message": {
        "role": "user",
        "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
            {"type": "text", "text": "이미지에 보이는 도형 두 개의 색과 모양, 그리고 적힌 글자를 JSON으로 답해."},
        ],
    },
}
schema = {
    "type": "object",
    "properties": {
        "shapes": {"type": "array", "items": {"type": "object", "properties": {"color": {"type": "string"}, "shape": {"type": "string"}}, "required": ["color", "shape"]}},
        "text": {"type": "string"},
    },
    "required": ["shapes", "text"],
}
cmd = [
    shutil.which("claude") or "claude", "-p",
    "--input-format", "stream-json",
    "--output-format", "stream-json", "--verbose",
    "--tools", "",
    "--json-schema", json.dumps(schema),
]
p = subprocess.run(cmd, input=json.dumps(msg) + "\n", capture_output=True, text=True, encoding="utf-8", timeout=180)
print("exit", p.returncode)
for line in p.stdout.splitlines():
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        continue
    if ev.get("type") == "result":
        print(json.dumps({k: ev.get(k) for k in ("subtype", "is_error", "result", "structured_output", "total_cost_usd", "duration_ms")}, ensure_ascii=False, indent=1))
if p.stderr:
    print("stderr:", p.stderr[:800])
