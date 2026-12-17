#!/usr/bin/env python3
"""從環境部「環境資料開放平臺」抓取各測站的空氣品質指標（AQI），
把最新一小時加進 data/aqi.json，並保留最近幾天的逐時資料，讓網頁可以播放變化。

只用 Python 標準函式庫，不需要安裝任何套件。
金鑰從環境變數 MOENV_API_KEY 讀取（在 GitHub Actions 由 Secrets 傳入）。

資料集：aqx_p_432「空氣品質指標(AQI)」，每小時更新，全台約 80 多個測站。

可選的環境變數：
  KEEP_DAYS   保留幾天的逐時資料，預設 3（3 天約 400 KB）
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://data.moenv.gov.tw/api/v2/aqx_p_432"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "aqi.json")
TW = timezone(timedelta(hours=8))


def get(d, *names, default=None):
    """不分大小寫取欄位，環境部偶爾會改欄位大小寫。"""
    if not isinstance(d, dict):
        return default
    low = {k.lower(): v for k, v in d.items()}
    for n in names:
        if n.lower() in low:
            return low[n.lower()]
    return default


def num(v):
    """把 "12"、"12.3" 轉成數字；空字串、"-"、"ND" 之類轉成 None。"""
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    if f != f or f < 0:
        return None
    return int(f) if f.is_integer() else round(f, 2)


def fetch(key):
    params = {"api_key": key, "format": "JSON", "limit": "1000", "offset": "0"}
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "aqi-map-updater"})
    with urllib.request.urlopen(req, timeout=90) as r:
        body = json.load(r)
    # 平臺有時直接回傳陣列，有時包在 {"records": [...]} 裡
    recs = body if isinstance(body, list) else get(body, "records", default=None)
    if not isinstance(recs, list) or not recs:
        raise RuntimeError("環境部沒有回傳測站資料：" + json.dumps(body, ensure_ascii=False)[:300])
    print(f"aqx_p_432：取得 {len(recs)} 個測站")
    return recs


def parse_time(s):
    s = str(s or "").strip().replace("/", "-")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d %H:00")
        except ValueError:
            pass
    return None


def main():
    key = os.environ.get("MOENV_API_KEY", "").strip()
    if not key:
        sys.exit("沒有設定 MOENV_API_KEY（請到 GitHub repo 的 Settings → Secrets 新增）。")
    keep = int(os.environ.get("KEEP_DAYS", "3") or 3)

    try:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if data.get("source") != "MOENV":  # 範例資料，第一次抓到真資料就整個換掉
        data = {}
    stations = data.get("stations", {})
    frames = {fr["t"]: fr for fr in data.get("frames", [])}

    newest = None
    for r in fetch(key):
        sid = str(get(r, "siteid", default="") or "").strip()
        name = str(get(r, "sitename", default="") or "").strip()
        try:
            lat, lon = float(get(r, "latitude")), float(get(r, "longitude"))
        except (TypeError, ValueError):
            lat = lon = None
        t = parse_time(get(r, "publishtime"))
        if not name or lat is None or lon is None or not t:
            continue
        sid = sid or name
        stations[sid] = {"n": name, "c": str(get(r, "county", default="") or "").strip(),
                         "lat": round(float(lat), 5), "lon": round(float(lon), 5)}
        # 每站一列：[AQI, PM2.5, PM10, O3_8hr, 主要污染物, 狀態, PM2.5移動平均, PM10移動平均, O3, NO2, SO2, CO, 風速, 風向]
        row = [num(get(r, "aqi")), num(get(r, "pm2.5")), num(get(r, "pm10")), num(get(r, "o3_8hr")),
               str(get(r, "pollutant", default="") or "").strip(), str(get(r, "status", default="") or "").strip(),
               num(get(r, "pm2.5_avg")), num(get(r, "pm10_avg")), num(get(r, "o3")), num(get(r, "no2")),
               num(get(r, "so2")), num(get(r, "co")), num(get(r, "wind_speed")), num(get(r, "wind_direc"))]
        frames.setdefault(t, {"t": t, "v": {}})["v"][sid] = row
        newest = max(newest or t, t)

    if not newest:
        sys.exit("環境部回傳的資料都沒有時間或座標，先不更新。")
    cutoff = (datetime.strptime(newest, "%Y-%m-%d %H:%M") - timedelta(days=keep)).strftime("%Y-%m-%d %H:%M")
    fr = [frames[t] for t in sorted(frames) if t > cutoff]
    out = {
        "source": "MOENV",
        "dataset": "aqx_p_432",
        "fields": ["aqi", "pm2.5", "pm10", "o3_8hr", "pollutant", "status", "pm2.5_avg", "pm10_avg",
                   "o3", "no2", "so2", "co", "wind_speed", "wind_direc"],
        "updated": datetime.now(TW).strftime("%Y-%m-%d %H:%M"),
        "latest": newest,
        "stations": dict(sorted(stations.items())),
        "frames": fr,
    }
    if data.get("frames") == out["frames"] and data.get("stations") == out["stations"]:
        print(f"環境部還沒發布新的一小時（最新仍是 {newest}），不更新檔案。")
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"最新資料時間 {newest}，共保留 {len(fr)} 個小時、{len(stations)} 個測站。")


if __name__ == "__main__":
    main()
