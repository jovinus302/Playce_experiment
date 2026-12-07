"""이미지를 열어 보지 않고 메타데이터만으로 표본을 고른다(사용자가 "있는 것으로만" 하라고 한 경우).

규칙(모두 가정):
- 갤러리: 인물 태그 0, 카메라 파일명(YYYYMMDD_HHMMSS)만. 1~11월에서 달마다 1장 + 10월 사진과 같은 이벤트(3시간 이내) 1장
  → 12장. 같은 이벤트 2장은 '중복 근거를 1번으로 세는지' 확인용이다.
- 스크린샷: 인물 태그 0. 1~12월 달마다 1장 → 12장. 메모가 없어서 스크린샷이 메모 역할을 겸한다.
- stage: 1~6월은 1, 7~12월은 2. 상반기를 먼저 먹이고 하반기를 나중에 먹인다.
- 무작위는 seed 로 고정해 다시 돌려도 같은 표본이 나온다.
결과: samples/manifest.csv 와 확인용 썸네일 시트 samples/review_sheet.jpg (로컬에서만 본다).
사용: python -I exp/select.py samples/ [seed]
"""
import csv
import random
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image, ImageDraw, ImageOps  # noqa: E402

from prepare import lp  # noqa: E402

out = Path(sys.argv[1])
rnd = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 2026)


def load(kind):
    rows = list(csv.DictReader(open(out / f"candidates_{kind}.csv", encoding="utf-8-sig")))
    return [r for r in rows if r["people_count"] == "0" and r["captured_at"]]


gal = [r for r in load("gallery") if re.match(r"\d{8}_\d{6}", Path(r["file"]).name)]
scr = load("scrap")
pick = []
for m in range(1, 12):
    pool = [r for r in gal if r["captured_at"][:7] == f"2026-{m:02d}"]
    if pool:
        g = rnd.choice(pool)
        pick.append(("gallery", g))
        if m == 10:  # 같은 이벤트의 두 번째 사진
            t = datetime.fromisoformat(g["captured_at"])
            same = [r for r in pool if r is not g and abs((datetime.fromisoformat(r["captured_at"]) - t).total_seconds()) <= 3 * 3600]
            if same:
                pick.append(("gallery", rnd.choice(same)))
for m in range(1, 13):
    pool = [r for r in scr if r["captured_at"][:7] == f"2026-{m:02d}"]
    if pool:
        pick.append(("scrap", rnd.choice(pool)))

rows, n = [], {"gallery": 0, "scrap": 0}
for src, r in sorted(pick, key=lambda x: x[1]["captured_at"]):
    n[src] += 1
    sid = f"{'g' if src == 'gallery' else 's'}{n[src]:02d}"
    rows.append({"id": sid, "source": src, "file": r["file"], "captured_at": r["captured_at"], "note": "",
                 "stage": 1 if int(r["captured_at"][5:7]) <= 6 else 2})
with open(out / "manifest.csv", "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "source", "file", "captured_at", "note", "stage"])
    w.writeheader()
    w.writerows(rows)
print(f"manifest: 갤러리 {n['gallery']}, 스크린샷 {n['scrap']}, stage1 {sum(r['stage'] == 1 for r in rows)}, stage2 {sum(r['stage'] == 2 for r in rows)}")

TH, COLS = 360, 6
sheet = Image.new("RGB", (COLS * TH, ((len(rows) + COLS - 1) // COLS) * (TH + 22)), "white")
d = ImageDraw.Draw(sheet)
for i, r in enumerate(rows):
    with Image.open(lp(r["file"])) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((TH - 6, TH - 6))
        x, y = (i % COLS) * TH, (i // COLS) * (TH + 22)
        sheet.paste(im, (x + (TH - im.width) // 2, y + (TH - im.height) // 2))
        d.text((x + 6, y + TH + 4), f"{r['id']}  {r['captured_at'][:10]}  stage{r['stage']}", fill="black")
sheet.save(out / "review_sheet.jpg", quality=85)
print("확인용 시트:", out / "review_sheet.jpg")
