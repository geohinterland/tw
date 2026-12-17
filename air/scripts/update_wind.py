#!/usr/bin/env python3
"""從 Open-Meteo 抓台灣周邊的風場網格（地面 10 公尺風），寫入 data/wind.json，
給網頁畫類似 Windy 的風場動畫，同時抓海平面氣壓（pressure_msl）畫等壓線。

Open-Meteo 是免費、免金鑰的國際氣象資料服務，整合各國氣象機構的數值模式
（包含 ECMWF、日本氣象廳、美國 NOAA GFS 等）。非商業用途免費。
網格：東經 116–126 度、北緯 19.5–27.5 度，每 0.5 度一點，共 357 點，涵蓋整張地圖。
保留最近 3 天到現在這個小時的逐時資料，和空氣品質資料的時間對齊。

只用 Python 標準函式庫，不需要安裝任何套件，也不需要金鑰。
"""
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.open-meteo.com/v1/forecast"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "wind.json")
TW = timezone(timedelta(hours=8))
LON0, LAT0, STEP, NX, NY = 116.0, 19.5, 0.5, 21, 17
BATCH = 100
PAST_DAYS = int(os.environ.get("KEEP_DAYS", "3") or 3)


def fetch(points):
    params = {
        "latitude": ",".join(f"{la:.2f}" for la, lo in points),
        "longitude": ",".join(f"{lo:.2f}" for la, lo in points),
        "hourly": "wind_speed_10m,wind_direction_10m,pressure_msl",
        "wind_speed_unit": "ms",
        "timezone": "Asia/Taipei",
        "past_days": str(PAST_DAYS),
        "forecast_days": "1",
    }
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "aqi-map-wind-updater"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                body = json.load(r)
            break
        except Exception as e:  # 偶爾逾時就重試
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
    pts = [(LAT0 + j * STEP, LON0 + i * STEP) for j in range(NY) for i in range(NX)]  # 由南到北、由西到東
    res = []
    for k in range(0, len(pts), BATCH):
        res += fetch(pts[k:k + BATCH])
    times = [t.replace("T", " ") for t in res[0]["hourly"]["time"]]
    now = datetime.now(TW).strftime("%Y-%m-%d %H:00")
    keep = [i for i, t in enumerate(times) if t <= now]
    if not keep:
        sys.exit("Open-Meteo 沒有回傳到現在為止的資料。")
    U, V, PR = [], [], []
    for i in keep:
        u, v = [], []
        PR.append([None if p["hourly"].get("pressure_msl", [None] * (i + 1))[i] is None
                   else round(p["hourly"]["pressure_msl"][i] * 10) for p in res])  # 海平面氣壓，單位 0.1 hPa
        for p in res:
            s = p["hourly"]["wind_speed_10m"][i]
            d = p["hourly"]["wind_direction_10m"][i]
            if s is None or d is None:
                u.append(None); v.append(None); continue
            r = math.radians(d)  # 風向是「風從哪裡吹來」
            u.append(round(-s * math.sin(r) * 10))  # 單位 0.1 m/s，向東為正
            v.append(round(-s * math.cos(r) * 10))  # 向北為正
        U.append(u); V.append(v)
    out = {
        "source": "Open-Meteo",
        "updated": datetime.now(TW).strftime("%Y-%m-%d %H:%M"),
        "grid": {"lon0": LON0, "lat0": LAT0, "step": STEP, "nx": NX, "ny": NY},
        "unit": "0.1 m/s",
        "times": [times[i] for i in keep],
        "u": U,
        "v": V,
        "p": PR,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"風場：{len(pts)} 個網格點、{len(keep)} 個小時，最新 {out['times'][-1]}")


if __name__ == "__main__":
    main()
