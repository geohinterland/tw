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


DEFAULT_COLS = ["date", "time", "lat", "lon", "depth", "ml", "nstn", "dmin", "gap",
                "trms", "erh", "erz", "fixed", "nph", "quality"]  # GDMS 地震目錄的欄位順序
ALIASES = {"latitude": "lat", "longitude": "lon", "mag": "ml", "magnitude": "ml",
           "ml(local magnitude)": "ml", "depth(km)": "depth"}


def parse_time(date, time):
    date = date.strip().replace("/", "-")
    time = time.strip()
    if not time and ("T" in date or " " in date):  # 日期時間在同一欄
        date, time = re.split(r"[T ]", date, maxsplit=1)
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})$", date)
    t = re.match(r"(\d{1,2}):(\d{1,2})(?::(\d{1,2})(?:\.\d+)?)?", time)
    if not m or not t:
        return None
    return datetime(int(m[1]), int(m[2]), int(m[3]), int(t[1]), int(t[2]), int(t[3] or 0))


def read_catalog(path):
    """回傳 (地震列表, 說明文字)。讀不懂的檔案回傳空列表並說明原因，不會中斷其他檔案。"""
    name = os.path.basename(path)
    raw = open(path, "rb").read()
    if raw[:2] == b"PK":
        return [], f"看起來是 Excel 或 zip 檔，不是 CSV。請直接用 GDMS 下載的 CSV，或在 Excel 另存為「CSV UTF-8」。"
    for enc in ("utf-8-sig", "big5", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if not lines:
        return [], f"是空的"
    sep = "," if lines[0].count(",") >= 4 else ("\t" if "\t" in lines[0] else None)
    if sep:
        rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO("\n".join(lines)), delimiter=sep)]
    else:  # 以空白分隔的文字檔
        rows = [l.split() for l in lines]

    # 找標題列：前 5 行中含 lat 和 lon 的那一行
    head_i, cols = None, None
    for i, r in enumerate(rows[:5]):
        c = [ALIASES.get(x.strip().strip('"').lower(), x.strip().strip('"').lower()) for x in r]
        if "lat" in c and "lon" in c:
            head_i, cols = i, c
            break
    note = ""
    if cols is None:
        if rows and re.match(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", rows[0][0]):
            head_i, cols = -1, DEFAULT_COLS  # 沒有標題列（例如拆檔後的第二個檔），用 GDMS 欄位順序
            note = "（沒有標題列，依 GDMS 預設欄位順序讀取）"
        else:
            return [], f"找不到標題列，第一行是：{lines[0][:120]}"
    need = ["date", "time", "lat", "lon", "depth", "ml"]
    if "time" not in cols and "date" in cols:
        cols = cols + ["time"]  # 日期時間在同一欄
    miss = [c for c in need if c not in cols]
    if miss:
        return [], f"缺少欄位 {miss}，實際欄位是 {cols}"
    ix = {c: cols.index(c) for c in need}
    out, bad, sample_bad = [], 0, ""
    for r in rows[head_i + 1:]:
        try:
            utc = parse_time(r[ix["date"]], r[ix["time"]] if ix["time"] < len(r) else "")
            q = dict(lat=float(r[ix["lat"]]), lon=float(r[ix["lon"]]),
                     d=float(r[ix["depth"]]), m=float(r[ix["ml"]]))
        except (ValueError, IndexError):
            utc = None
        if utc:
            q["dt"] = utc + timedelta(hours=8)  # GDMS 時間是 UTC，換成台灣時間
            out.append(q)
        else:
            bad += 1
            sample_bad = sample_bad or ",".join(r)[:120]
    if bad:
        note += f"；有 {bad} 行讀不懂，例如：{sample_bad}"
        if not out and re.match(r"^\d{1,2}:\d{2}\.\d$", rows[head_i + 1][ix["time"]] if len(rows) > head_i + 1 else ""):
            note += "。time 欄位變成「分:秒」格式，通常是用 Excel 開過再存檔造成的，請重新下載原始 CSV。"
    return out, note


def find_files():
    """找 catalog/ 裡所有檔案（不限副檔名），以及 repo 裡任何檔名以 GDMS 開頭的檔案。"""
    repo = os.path.abspath(os.path.join(HERE, "..", ".."))
    found = set()
    if os.path.isdir(CAT_DIR):
        for f in os.listdir(CAT_DIR):
            p = os.path.join(CAT_DIR, f)
            if os.path.isfile(p) and f.lower() not in ("readme.md", ".gitkeep") and not f.startswith("."):
                found.add(os.path.abspath(p))
    for root, dirs, fs in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for f in fs:
            if f.lower().startswith("gdms") and not f.lower().endswith((".md", ".py", ".json", ".yml")):
                found.add(os.path.abspath(os.path.join(root, f)))
    return sorted(found)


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
    files = find_files()
    repo = os.path.abspath(os.path.join(HERE, "..", ".."))
    if not files:
        print("找不到地震目錄檔：earthquake/catalog/ 裡沒有檔案，repo 裡也沒有檔名以 GDMS 開頭的檔案。略過。")
        return
    print("找到地震目錄檔：" + "、".join(os.path.relpath(f, repo) for f in files))
    with open(OUT, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("source") != "CWA":
        data = {"source": "CWA", "quakes": []}
    quakes = data["quakes"]
    have = {q["no"] for q in quakes}

    new_nos = set()
    for path in files:
        rows, note = read_catalog(path)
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
        if not rows:
            print(f"⚠ {os.path.relpath(path, repo)} 沒有匯入：{note.lstrip('；')}")
        else:
            print(f"{os.path.relpath(path, repo)}：讀到 {len(rows)} 筆，其中 ML {min_ml} 以上的新地震 {n} 筆{note}")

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
