#!/usr/bin/env python3
"""從 Open-Meteo 海洋 API 抓台灣周邊的海表面溫度（SST），寫入 data/sst.json。

資料來自法國氣象局（Météo-France）的海溫分析，解析度約 0.08 度，
Open-Meteo 免費、免金鑰（非商業用途）。海溫變化慢，一天只抓一次。
網格：東經 116–126 度、北緯 19.5–27.5 度，每 1/3 度一點，共 775 點。
只用 Python 標準函式庫。
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://marine-api.open-meteo.com/v1/marine"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "sst.json")
TW = timezone(timedelta(hours=8))
LON0, LAT0, STEP, NX, NY = 116.0, 19.5, 1 / 3, 31, 25
BATCH = 100
MIN_HOURS = float(os.environ.get("SST_EVERY_HOURS", "20") or 20)


def fetch(points):
    params = {
        "latitude": ",".join(f"{la:.3f}" for la, lo in points),
        "longitude": ",".join(f"{lo:.3f}" for la, lo in points),
        "hourly": "sea_surface_temperature",
        "timezone": "Asia/Taipei",
        "forecast_days": "1",
    }
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "aqi-map-sst-updater"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = json.load(r)
            break
        except Exception as e:
            if attempt == 2:
                raise
            print(f"重試（{e}）")
            time.sleep(5)
    if isinstance(body, dict):
        if body.get("error"):
            raise RuntimeError("Open-Meteo 回傳錯誤：" + str(body.get("reason")))
        body = [body]
    if len(body) != len(points):
        raise RuntimeError(f"Open-Meteo 回傳 {len(body)} 點，預期 {len(points)} 點")
    return body


def main():
    now = datetime.now(TW)
    try:
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
        if old.get("source") == "Open-Meteo" and old.get("updated"):
            age = now - datetime.strptime(old["updated"], "%Y-%m-%d %H:%M").replace(tzinfo=TW)
            if age < timedelta(hours=MIN_HOURS):
                print(f"海溫 {age.total_seconds() / 3600:.1f} 小時前才更新過，這次不抓。")
                return
    except (OSError, ValueError, KeyError):
        pass
    pts = [(LAT0 + j * STEP, LON0 + i * STEP) for j in range(NY) for i in range(NX)]  # 由南到北、由西到東
    res = []
    for k in range(0, len(pts), BATCH):
        res += fetch(pts[k:k + BATCH])
    times = [t.replace("T", " ") for t in res[0]["hourly"]["time"]]
    hour = now.strftime("%Y-%m-%d %H:00")
    idx = max([i for i, t in enumerate(times) if t <= hour] or [0])
    vals = []
    for p in res:
        v = (p.get("hourly") or {}).get("sea_surface_temperature", [None] * len(times))[idx]
        vals.append(None if v is None else round(v * 10))  # 單位 0.1°C
    if sum(v is not None for v in vals) < 20:
        sys.exit("Open-Meteo 幾乎沒有回傳海溫資料，先不更新。")
    out = {
        "source": "Open-Meteo",
        "model": "Météo-France SST",
        "updated": now.strftime("%Y-%m-%d %H:%M"),
        "time": times[idx],
        "grid": {"lon0": LON0, "lat0": LAT0, "step": round(STEP, 6), "nx": NX, "ny": NY},
        "unit": "0.1 °C",
        "v": vals,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"海溫：{len(pts)} 個網格點，時間 {times[idx]}，有值 {sum(v is not None for v in vals)} 點。")


if __name__ == "__main__":
    main()
