"""모델로 많이 훑은 뒤 표본 고르기 (12/7 시헌 님 선택: "모델로 많이 훑은 뒤 골라").

1) sheets: 후보에서 사진은 하루 최대 4장(촬영 몰린 날의 편중을 줄이려고, 가정), 스크린샷은 전부를 골라
   4x4 썸네일 시트(셀 256px, 번호 표시, EXIF 없음)로 만든다.  → samples/triage/sheet_*.jpg, index.csv
2) classify: 시트마다 모델이 셀별로 짧은 설명·주제 태그·남의 얼굴/사적 정보 여부·개인 신호 강도를 낸다. → triage.jsonl
3) pick: 분류표(텍스트만)를 모델에 주고, 사진·스크린샷을 N_PICK(100)개씩 고르게 한다.
   기준(12/7 '최대한 목적 달성', '100장씩'에 따라 확대): 남의 사적 정보 제외, 동행 사진 일부 허용, 개인 신호가 강한 것, 사진과 스크린샷에 걸쳐 주제가 겹치는 묶음(교차 맥락 재료),
   같은 이벤트 사진 2장 1쌍 포함. 고른 이유는 manifest 옆 pick_rationale.json 에 남긴다.
사용: python -I exp/triage.py sheets|classify|pick samples/
"""
from __future__ import annotations

import csv
import json
import random
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image, ImageDraw, ImageFont, ImageOps  # noqa: E402

import llm  # noqa: E402
from prepare import lp  # noqa: E402

CELL, GRID = 256, 4
PER_DAY = 4
N_PICK = 100  # 12/7 시헌 님: '100장씩은 골라야지'

CLASSIFY = {
    "type": "object",
    "properties": {
        "cells": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer"},
                    "desc": {"type": "string", "maxLength": 40},
                    "topics": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
                    "others_face": {"type": "boolean", "description": "알아볼 수 있는 다른 사람 얼굴"},
                    "private_info": {"type": "boolean", "description": "남의 대화·이름·계정·연락처·금융 정보"},
                    "signal": {"type": "integer", "minimum": 1, "maximum": 5,
                               "description": "사용자의 관심·취향·의도를 얼마나 드러내나 (1 일상 잡음 ~ 5 뚜렷함)"},
                },
                "required": ["n", "desc", "topics", "others_face", "private_info", "signal"],
            },
        }
    },
    "required": ["cells"],
}
PICK = {
    "type": "object",
    "properties": {
        "themes": {"type": "array", "items": {"type": "object", "properties": {
            "theme": {"type": "string"}, "why": {"type": "string"}}, "required": ["theme", "why"]}},
        "gallery": {"type": "array", "items": {"type": "string"}, "minItems": N_PICK, "maxItems": N_PICK},
        "scrap": {"type": "array", "items": {"type": "string"}, "minItems": N_PICK, "maxItems": N_PICK},
        "same_event_pair": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "string"},
    },
    "required": ["themes", "gallery", "scrap", "same_event_pair", "notes"],
}


def sheets(out: Path) -> None:
    rnd = random.Random(2026)
    load = lambda k: [r for r in csv.DictReader(open(out / f"candidates_{k}.csv", encoding="utf-8-sig"))  # noqa: E731
                      if r["people_count"] == "0" and r["captured_at"]]
    gal = [r for r in load("gallery") if re.match(r"\d{8}_\d{6}", Path(r["file"]).name)]
    by_day = defaultdict(list)
    for r in gal:
        by_day[r["captured_at"][:10]].append(r)
    pool = [("gallery", r) for d in sorted(by_day) for r in rnd.sample(by_day[d], min(PER_DAY, len(by_day[d])))]
    pool += [("scrap", r) for r in load("scrap")]
    tdir = out / "triage"
    tdir.mkdir(parents=True, exist_ok=True)
    try:
        font = ImageFont.truetype("arialbd.ttf", 34)
    except OSError:
        font = ImageFont.load_default()
    rows = []
    for kind in ("gallery", "scrap"):
        items = [r for k, r in pool if k == kind]
        for si in range(0, len(items), GRID * GRID):
            chunk = items[si: si + GRID * GRID]
            sheet = Image.new("RGB", (GRID * CELL, GRID * CELL), "white")
            dr = ImageDraw.Draw(sheet)
            name = f"{kind[0]}{si // (GRID * GRID) + 1:03d}"
            for i, r in enumerate(chunk):
                with Image.open(lp(r["file"])) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((CELL - 4, CELL - 4))
                x, y = (i % GRID) * CELL, (i // GRID) * CELL
                sheet.paste(im, (x + (CELL - im.width) // 2, y + (CELL - im.height) // 2))
                dr.rectangle((x, y, x + 52, y + 40), fill="yellow")
                dr.text((x + 4, y + 2), str(i + 1), fill="black", font=font)
                rows.append({"sheet": name, "n": i + 1, "kind": kind, "file": r["file"], "captured_at": r["captured_at"]})
            sheet.save(tdir / f"{name}.jpg", quality=80)
    with open(tdir / "index.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"시트 {len({r['sheet'] for r in rows})}장, 항목 {len(rows)}개 (사진 {sum(r['kind'] == 'gallery' for r in rows)}, 스크린샷 {sum(r['kind'] == 'scrap' for r in rows)})")


def classify(out: Path) -> None:
    tdir = out / "triage"
    idx = list(csv.DictReader(open(tdir / "index.csv", encoding="utf-8-sig")))
    done = set()
    res_f = tdir / "triage.jsonl"
    if res_f.exists():
        done = {json.loads(line)["sheet"] for line in res_f.open(encoding="utf-8")}
    names = sorted({r["sheet"] for r in idx} - done)
    log = tdir / "calls.jsonl"

    def one(name):
        n = sum(1 for r in idx if r["sheet"] == name)
        kind = "갤러리 사진" if name.startswith("g") else "스크린샷"
        prompt = (f"한 사람의 {kind} {n}장을 4x4 격자로 모은 이미지다. 각 칸 왼쪽 위 노란 칸의 번호(1~{n})별로 답하라. "
                  "desc 는 무엇인지 40자 이내, topics 는 관심사 주제 최대 3개(예: 러닝, 카페, 인테리어, 여행, 음식, 게임, 쇼핑, 업무). "
                  "다른 사람 얼굴이 알아볼 수 있게 보이면 others_face, 남의 대화·이름·계정·연락처·금융 정보가 보이면 private_info. "
                  "signal 은 이 사람의 관심·취향·의도를 얼마나 드러내는지 1~5. 사람 이름이나 얼굴 특징은 적지 않는다.")
        try:
            r = llm.call([llm.image(tdir / f"{name}.jpg"), llm.text(prompt)], CLASSIFY, log=log, tag=f"triage:{name}")
            return name, r["structured"]["cells"], None
        except llm.LLMError as e:
            return name, None, str(e)

    with ThreadPoolExecutor(4) as ex, res_f.open("a", encoding="utf-8") as fh:
        for k, (name, cells, err) in enumerate(ex.map(one, names), 1):
            if err:
                print("실패", name, err[:200])
                continue
            fh.write(json.dumps({"sheet": name, "cells": cells}, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"{k}/{len(names)} {name}: {len(cells)}칸")


def pick(out: Path) -> None:
    tdir = out / "triage"
    idx = {(r["sheet"], int(r["n"])): r for r in csv.DictReader(open(tdir / "index.csv", encoding="utf-8-sig"))}
    table = []
    for line in (tdir / "triage.jsonl").open(encoding="utf-8"):
        s = json.loads(line)
        for c in s["cells"]:
            key = (s["sheet"], c["n"])
            if key not in idx or c["private_info"] or c["signal"] < 2:  # 12/7: 동행 얼굴은 허용(관계 맥락), 남의 사적 정보만 제외
                continue
            r = idx[key]
            table.append({"id": f"{s['sheet']}-{c['n']}", "kind": r["kind"], "at": r["captured_at"][:16],
                          "desc": c["desc"], "topics": c["topics"], "signal": c["signal"], "others_face": c["others_face"]})
    print(f"후보(사적 정보 없음, signal≥2): 사진 {sum(t['kind'] == 'gallery' for t in table)}, 스크린샷 {sum(t['kind'] == 'scrap' for t in table)}")
    prompt = ("아래는 한 사람의 사진·스크린샷 분류표다(남의 사적 정보가 있는 것은 이미 뺐다. others_face 는 동행이 찍힌 것). "
              "에이전트에게 먹여서 이 사람을 이해시키는 실험에 쓸 표본을 고른다. 사진 " + str(N_PICK) + "개(gallery), 스크린샷 " + str(N_PICK) + "개(scrap).\n"
              "- 이 사람의 관심·취향이 반복해서 드러나는 주제 2~4개를 themes 로 정하고, 각 주제가 사진과 스크린샷 양쪽에 나오게 고른다"
              "(서로 다른 소스를 이어야 보이는 것이 생기도록).\n- 주제와 무관하지만 개인 신호가 강한 것도 몇 개 섞어 편향을 줄인다.\n"
              "- 동행이 찍힌 사진(others_face)도 관계 맥락으로 일부 넣는다.\n"
              "- 신호가 강한 것(signal 높은 것)을 우선한다. 시기가 1~12월에 퍼지게 한다.\n"
              "- 같은 날 같은 장소로 보이는 사진 묶음이 여러 개 들어가도 된다(중복 근거 처리 검증용). 그중 하나를 same_event_pair 에 적는다.\n"
              "- id 는 표의 id 그대로 쓴다.\n\n" + json.dumps(table, ensure_ascii=False))
    r = llm.call([llm.text(prompt)], PICK, log=tdir / "calls.jsonl", tag="triage:pick")
    p = r["structured"]
    byid = {f"{s}-{n}": v for (s, n), v in idx.items()}
    bad = [x for x in p["gallery"] + p["scrap"] if x not in byid or x not in {t["id"] for t in table}]
    if bad:
        sys.exit(f"표에 없는 id: {bad}")
    rows, n = [], {"gallery": 0, "scrap": 0}
    chosen = [("gallery", x) for x in p["gallery"]] + [("scrap", x) for x in p["scrap"]]
    for src, x in sorted(chosen, key=lambda t: byid[t[1]]["captured_at"]):
        n[src] += 1
        r0 = byid[x]
        rows.append({"id": f"{src[0]}{n[src]:02d}", "source": src, "file": r0["file"], "captured_at": r0["captured_at"],
                     "note": "", "stage": 1 if int(r0["captured_at"][5:7]) <= 6 else 2, "triage_id": x})
    with open(out / "manifest.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (out / "pick_rationale.json").write_text(json.dumps({**p, "map": {r["triage_id"]: r["id"] for r in rows}},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
    print("주제:", [t["theme"] for t in p["themes"]])
    print(f"manifest: stage1 {sum(r['stage'] == 1 for r in rows)}, stage2 {sum(r['stage'] == 2 for r in rows)}")


if __name__ == "__main__":
    {"sheets": sheets, "classify": classify, "pick": pick}[sys.argv[1]](Path(sys.argv[2]))
