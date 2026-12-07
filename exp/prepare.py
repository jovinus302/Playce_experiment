"""데이터 준비. 원본은 읽기만 하고 절대 수정·이동·삭제하지 않는다.

candidates: Takeout 폴더를 훑어 고를 후보 목록 CSV를 만든다(이미지는 열어 보지 않음, 이름·EXIF·사이드카만).
  python -I exp/prepare.py candidates <takeout 폴더> samples/
prepare: samples/manifest.csv 에 적힌 항목만 samples/items/ 로 복사한다.
  사진·스크린샷은 긴 변 1600px JPEG로 다시 저장(EXIF·GPS 제거), 메모는 UTF-8 텍스트로 복사.
  python -I exp/prepare.py prepare samples/manifest.csv samples/

manifest.csv 열: id,source,file,captured_at,note
  source = gallery | note | scrap, note 는 실험자 한 줄 설명(정답 비교용, 모델에는 넣지 않음)
  captured_at 이 비면 EXIF → 사이드카 photoTakenTime → 파일 수정 시각 순으로 채운다.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageOps

LONG_EDGE = 1600
IMG = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def lp(p: str | Path) -> Path:
    """Windows 긴 경로(한글 폴더 포함) 대응."""
    a = os.path.abspath(str(p))
    if os.name == "nt" and not a.startswith("\\\\?\\"):
        a = "\\\\?\\" + a
    return Path(a)


def exif_time(path: Path) -> str | None:
    try:
        with Image.open(path) as im:
            e = im.getexif()
            dt = e.get_ifd(0x8769).get(0x9003) or e.get(0x0132)
            if dt:
                return datetime.strptime(str(dt)[:19], "%Y:%m:%d %H:%M:%S").isoformat() + "+09:00"  # 가정: 촬영 기기 시간대 KST
    except Exception:  # noqa: BLE001
        pass
    return None


def sidecar(path: Path) -> dict:
    for cand in (path.with_name(path.name + ".supplemental-metadata.json"), path.with_name(path.name + ".json")):
        if cand.exists():
            try:
                return json.loads(cand.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                return {}
    return {}


def sidecar_time(path: Path) -> str | None:
    ts = (sidecar(path).get("photoTakenTime") or {}).get("timestamp")
    if ts:
        return datetime.fromtimestamp(int(ts), timezone.utc).astimezone().isoformat()
    return None


def gps(path: Path) -> tuple[float, float] | None:
    """좌표는 이벤트 묶기에만 쓰고 모델에는 보내지 않는다."""
    g = (sidecar(path).get("geoData") or {})
    if g.get("latitude") or g.get("longitude"):
        return float(g["latitude"]), float(g["longitude"])
    try:
        with Image.open(path) as im:
            e = im.getexif().get_ifd(0x8825)
            if e and 2 in e and 4 in e:
                f = lambda v, ref: (-1 if ref in ("S", "W") else 1) * (float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600)
                return f(e[2], e.get(1, "N")), f(e[4], e.get(3, "E"))
    except Exception:  # noqa: BLE001
        pass
    return None


def km(a, b) -> float:
    import math
    dy = (a[0] - b[0]) * 111.0
    dx = (a[1] - b[1]) * 111.0 * math.cos(math.radians(a[0]))
    return (dx * dx + dy * dy) ** 0.5


EVENT_GAP_H, EVENT_KM = 3, 1.0  # 가정: 갤러리 사진끼리 3시간 이내·1km 이내면 같은 이벤트


def assign_events(items: list[dict]) -> None:
    """리뷰 3.3 Independence: 같은 이벤트의 사진 여러 장을 하나의 근거로 묶는다.
    메모·스크랩은 하나하나를 독립 이벤트로 본다(가정)."""
    gal = sorted([x for x in items if x["source"] == "gallery"], key=lambda x: x["timestamp"])
    n, prev = 0, None
    for x in gal:
        t = datetime.fromisoformat(x["timestamp"])
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone(timedelta(hours=9)))  # 가정: 시간대가 없으면 KST
        same = False
        if prev is not None:
            dt_h = abs((t - prev["_t"]).total_seconds()) / 3600
            close = x["_gps"] is None or prev["_gps"] is None or km(x["_gps"], prev["_gps"]) <= EVENT_KM
            same = dt_h <= EVENT_GAP_H and close
        if not same:
            n += 1
        x["event_id"] = f"ev_g{n}"
        x["_t"] = t
        prev = x
    for x in items:
        x.setdefault("event_id", f"ev_{x['id']}")
        x.pop("_t", None)
        x.pop("_gps", None)


def candidates(root: str, out: str) -> None:
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for d, _, fs in os.walk(lp(root)):
        for f in fs:
            p = Path(d) / f
            if p.suffix.lower() not in IMG:
                continue
            sc = sidecar(p)
            geo = sc.get("geoData") or {}
            rows.append({
                "kind": "scrap" if re.match(r"(?i)screenshot", f) else "gallery",
                "file": str(p).removeprefix("\\\\?\\"),
                "captured_at": exif_time(p) or sidecar_time(p) or "",
                "has_gps": bool(geo.get("latitude") or geo.get("longitude")),
                "people_count": len(sc.get("people") or []),  # 이름은 쓰지 않는다
            })
    rows.sort(key=lambda r: r["captured_at"])
    for kind in ("gallery", "scrap"):
        sel = [r for r in rows if r["kind"] == kind]
        f = out_dir / f"candidates_{kind}.csv"
        with f.open("w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(sel)
        print(f"{f}: {len(sel)}개")
    tmpl = out_dir / "manifest.csv"
    if not tmpl.exists():
        tmpl.write_text("id,source,file,captured_at,note\n", encoding="utf-8-sig")
        print(f"{tmpl}: 빈 매니페스트를 만들었다. 고른 항목을 채워 넣는다.")


def prepare(manifest: str, out: str) -> None:
    items = Path(out) / "items"
    items.mkdir(parents=True, exist_ok=True)
    resolved = []
    with open(manifest, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            src = lp(r["file"])
            if not src.exists():
                print("없음:", r["id"], r["file"])
                continue
            ts = r.get("captured_at") or ""
            kind = "captured"
            if r["source"] in ("gallery", "scrap"):
                ts = ts or exif_time(src) or sidecar_time(src) or ""
                dst = items / f"{r['id']}.jpg"
                with Image.open(src) as im:  # 읽기 전용으로 열고 새 파일에만 쓴다
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((LONG_EDGE, LONG_EDGE))
                    im.save(dst, "JPEG", quality=88)  # exif 인자를 넘기지 않으므로 GPS 등 메타데이터가 빠진다
            elif r["source"] == "note":
                dst = items / f"{r['id']}.txt"
                dst.write_text(src.read_text(encoding="utf-8-sig"), encoding="utf-8")
            else:
                print("알 수 없는 source:", r["source"])
                continue
            if not ts:
                ts = datetime.fromtimestamp(src.stat().st_mtime).astimezone().isoformat()
                kind = "file_mtime"  # 가정: 메모 작성 시각을 모를 때 파일 수정 시각으로 대신
            resolved.append({"id": r["id"], "source": r["source"], "item": str(dst), "timestamp": ts,
                             "timestamp_kind": kind, "note": r.get("note", ""), "stage": (r.get("stage") or "").strip(),
                             "_gps": gps(src) if r["source"] == "gallery" else None})
            print("준비:", r["id"], r["source"], ts)
    assign_events(resolved)
    f = Path(out) / "manifest.resolved.json"
    f.write_text(json.dumps(resolved, ensure_ascii=False, indent=1), encoding="utf-8")
    counts = {s: sum(1 for x in resolved if x["source"] == s) for s in ("gallery", "note", "scrap")}
    ev = len({x["event_id"] for x in resolved if x["source"] == "gallery"})
    print(f"{f}: {counts}, 갤러리 이벤트 {ev}개 (설계: 사진 10~12, 메모 6~8, 스크랩 6~8)")


if __name__ == "__main__":
    {"candidates": candidates, "prepare": prepare}[sys.argv[1]](*sys.argv[2:])
