#!/usr/bin/env python3
"""把 GDMS 下載的氣象署「地震目錄」CSV 匯入 data/earthquakes.json。

用法：把 CSV 放進 earthquake/catalog/，GitHub Actions 會自動執行本程式。
也可以在自己電腦執行：python earthquake/scripts/import_catalog.py

- 只用 Python 內建功能。
- GDMS 地震目錄的時間是 UTC，會自動加 8 小時換成台灣時間。
- 預設只匯入規模 ML 3.0 以上（環境變數 CATALOG_MIN_ML 可改）。
- 同一個地震如果已經有氣象署地震報告（有震度資料），就保留報告、略過目錄的這一筆。
- 可以重複執行，不會重複加入。
"""
import csv
import glob
import io
import json
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "earthquakes.json")
CAT_DIR = os.path.join(HERE, "..", "catalog")


def parse_time(date, time):
    date = date.strip().replace("/", "-")
    time = time.strip()
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})$", date)
    t = re.match(r"(\d{1,2}):(\d{1,2})(?::(\d{1,2})(?:\.\d+)?)?$", time)
    if not m or not t:
        return None
    return datetime(int(m[1]), int(m[2]), int(m[3]), int(t[1]), int(t[2]), int(t[3] or 0))


def read_catalog(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "big5", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if not lines:
        return []
    head = lines[0]
    if "," in head:
        rows = list(csv.reader(io.StringIO("\n".join(lines))))
    else:  # 以空白分隔的文字檔
        rows = [l.split() for l in lines]
    cols = [c.strip().lower() for c in rows[0]]
    need = ["date", "time", "lat", "lon", "depth", "ml"]
    if not all(c in cols for c in need):
        raise SystemExit(f"{os.path.basename(path)} 缺少欄位，需要 {need}，實際是 {cols}")
    ix = {c: cols.index(c) for c in need}
    out = []
    for r in rows[1:]:
        try:
            utc = parse_time(r[ix["date"]], r[ix["time"]])
            q = dict(lat=float(r[ix["lat"]]), lon=float(r[ix["lon"]]),
                     d=float(r[ix["depth"]]), m=float(r[ix["ml"]]))
        except (ValueError, IndexError):
            continue
        if utc:
            q["dt"] = utc + timedelta(hours=8)  # 換成台灣時間
            out.append(q)
    return out


def tw_time(q):
    return datetime.strptime(q["t"], "%Y-%m-%d %H:%M")


def same_event(a_dt, a, b_dt, b):
    """時間差 90 秒內、距離約 50 公里內，視為同一個地震。"""
    if abs((a_dt - b_dt).total_seconds()) > 90:
        return False
    return math.hypot(a["lat"] - b["lat"], (a["lon"] - b["lon"]) * math.cos(math.radians(a["lat"]))) < 0.45


def drop_catalog_duplicates(quakes):
    """有氣象署報告的地震，就刪掉目錄裡的同一筆。update_quakes.py 也會呼叫。"""
    reports = [(tw_time(q), q) for q in quakes if not q.get("cat")]
    by_min = {}
    for dt, q in reports:
        by_min.setdefault(dt.strftime("%Y%m%d%H%M"), []).append((dt, q))
    keep = []
    for q in quakes:
        if q.get("cat"):
            dt = datetime.strptime(q["no"][1:], "%Y%m%d%H%M%S")
            near = []
            for k in (-2, -1, 0, 1, 2):
                near += by_min.get((dt + timedelta(minutes=k)).strftime("%Y%m%d%H%M"), [])
            if any(same_event(dt, q, rdt, r) for rdt, r in near):
                continue
        keep.append(q)
    return keep


def main():
    min_ml = float(os.environ.get("CATALOG_MIN_ML", "3.0"))
    files = sorted(glob.glob(os.path.join(CAT_DIR, "*.csv")) + glob.glob(os.path.join(CAT_DIR, "*.txt")))
    if not files:
        print("earthquake/catalog/ 裡沒有地震目錄檔，略過。")
        return
    with open(OUT, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("source") != "CWA":
        data = {"source": "CWA", "quakes": []}
    quakes = data["quakes"]
    have = {q["no"] for q in quakes}

    new_nos = set()
    for path in files:
        rows = read_catalog(path)
        n = 0
        for r in rows:
            if r["m"] < min_ml:
                continue
            no = "C" + r["dt"].strftime("%Y%m%d%H%M%S")
            if no in have:
                continue
            have.add(no)
            quakes.append({
                "no": no,
                "t": r["dt"].strftime("%Y-%m-%d %H:%M"),
                "lat": round(r["lat"], 3),
                "lon": round(r["lon"], 3),
                "d": round(r["d"], 1),
                "m": round(r["m"], 1),
                "mt": "ML",
                "loc": "",
                "cat": 1,
            })
            n += 1
            new_nos.add(no)
        print(f"{os.path.basename(path)}：讀到 {len(rows)} 筆，其中 ML {min_ml} 以上的新地震 {n} 筆")

    quakes = drop_catalog_duplicates(quakes)
    added = sum(1 for q in quakes if q["no"] in new_nos)
    print(f"略過已有地震報告的重複地震 {len(new_nos) - added} 筆，實際新增 {added} 筆")
    if not added:
        print("沒有新資料。")
        return
    quakes.sort(key=lambda q: q["t"], reverse=True)
    data["quakes"] = quakes
    data["catalog"] = True
    data["start"] = quakes[-1]["t"][:10]
    data["updated"] = (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"完成，共 {len(quakes)} 筆。")


if __name__ == "__main__":
    sys.exit(main())
