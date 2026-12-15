#!/usr/bin/env python3
"""從中央氣象署開放資料平台抓取地震報告，合併後寫入 data/earthquakes.json。

只用 Python 標準函式庫，不需要安裝任何套件。
金鑰從環境變數 CWA_API_KEY 讀取（在 GitHub Actions 由 Secrets 傳入）。

可選的環境變數：
  CWA_DATASETS  要抓的資料集，逗號分隔。預設 E-A0015-001（顯著有感地震報告）。
                想連小區域有感地震也一起顯示，改成 E-A0015-001,E-A0016-001
  START_DATE    最早保留到哪一天，預設 2025-06-01
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://opendata.cwa.gov.tw/api/v1/rest/datastore/{}"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "earthquakes.json")
TW = timezone(timedelta(hours=8))
INT_ORDER = ["0級", "1級", "2級", "3級", "4級", "5弱", "5強", "6弱", "6強", "7級"]


def get(d, *names, default=None):
    """不分大小寫取欄位，氣象署偶爾會改欄位大小寫。"""
    if not isinstance(d, dict):
        return default
    low = {k.lower(): v for k, v in d.items()}
    for n in names:
        if n.lower() in low:
            return low[n.lower()]
    return default


def int_rank(s):
    s = str(s or "").strip()
    if s and s[-1].isdigit():
        s += "級"
    return INT_ORDER.index(s) if s in INT_ORDER else -1


def fetch(dataset, key, start):
    params = {
        "Authorization": key,
        "format": "JSON",
        "limit": "1000",
        "timeFrom": start + "T00:00:00",
    }
    url = API.format(dataset) + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "earthquake-map-updater"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if str(get(body, "success", default="true")).lower() != "true":
        raise RuntimeError(f"{dataset} 回傳失敗：{json.dumps(body, ensure_ascii=False)[:300]}")
    recs = get(body, "records", default={}) or {}
    return get(recs, "Earthquake", default=[]) or []


def convert(e, dataset):
    info = get(e, "EarthquakeInfo", default={}) or {}
    epi = get(info, "Epicenter", default={}) or {}
    mag = get(info, "EarthquakeMagnitude", "Magnitude", default={}) or {}
    t = str(get(info, "OriginTime", default="")).replace("T", " ")
    lat = get(epi, "EpicenterLatitude", "Latitude")
    lon = get(epi, "EpicenterLongitude", "Longitude")
    m = get(mag, "MagnitudeValue", "Value")
    if not t or lat is None or lon is None or m is None:
        return None
    depth = get(info, "FocalDepth", "Depth", default=0)

    # 各縣市最大震度
    counties = {}
    for a in (get(get(e, "Intensity", default={}) or {}, "ShakingArea", default=[]) or []):
        name = get(a, "CountyName", default="") or ""
        inten = str(get(a, "AreaIntensity", default="") or "")
        for c in [x.strip() for x in name.replace("、", ",").split(",") if x.strip()]:
            if int_rank(inten) > int_rank(counties.get(c)):
                counties[c] = inten
    areas = sorted(counties.items(), key=lambda kv: -int_rank(kv[1]))
    no = get(e, "EarthquakeNo", default="")
    return {
        "no": str(no) if no not in (None, "") else f"{dataset}-{t}",
        "t": t[:16],
        "lat": round(float(lat), 3),
        "lon": round(float(lon), 3),
        "d": round(float(depth), 1),
        "m": round(float(m), 1),
        "mt": "ML",
        "loc": str(get(epi, "Location", default="") or "").strip(),
        "mi": areas[0][1] if areas else "",
        "areas": [[c, i] for c, i in areas],
        "web": get(e, "Web", default="") or "",
        "img": get(e, "ReportImageURI", default="") or "",
        "small": dataset == "E-A0016-001",
    }


def main():
    key = os.environ.get("CWA_API_KEY", "").strip()
    if not key:
        sys.exit("找不到 CWA_API_KEY。請在 GitHub repo 的 Settings → Secrets and variables → Actions 新增。")
    datasets = [s.strip() for s in os.environ.get("CWA_DATASETS", "E-A0015-001").split(",") if s.strip()]
    start = os.environ.get("START_DATE", "2025-06-01")

    old = {}
    try:
        with open(OUT, encoding="utf-8") as f:
            prev = json.load(f)
        if prev.get("source") == "CWA":  # 第一次執行時丟掉範例用的 USGS 資料
            old = {q["no"]: q for q in prev.get("quakes", [])}
    except (FileNotFoundError, ValueError):
        pass

    merged = dict(old)
    got = 0
    for ds in datasets:
        for e in fetch(ds, key, start):
            q = convert(e, ds)
            if q and q["t"] >= start:
                merged[q["no"]] = q
                got += 1
    if not merged:
        sys.exit("氣象署沒有回傳任何地震資料，保留原檔案不動。")

    quakes = sorted(merged.values(), key=lambda q: q["t"], reverse=True)
    new_ids = set(merged) - set(old)
    if not new_ids and old and all(merged[k] == old[k] for k in old):
        print(f"抓到 {got} 筆，沒有新資料。")
        return

    out = {
        "source": "CWA",
        "datasets": datasets,
        "start": start,
        "updated": datetime.now(TW).strftime("%Y-%m-%d %H:%M"),
        "quakes": quakes,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"抓到 {got} 筆，新增 {len(new_ids)} 筆，共 {len(quakes)} 筆。")


if __name__ == "__main__":
    main()
