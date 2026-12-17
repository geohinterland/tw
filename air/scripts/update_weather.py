#!/usr/bin/env python3
"""從中央氣象署開放資料平台抓全台觀測站的氣溫與雨量，寫入 data/weather.json。

資料集（沿用地震地圖的氣象署授權碼 CWA_API_KEY）：
  O-A0001-001  自動氣象站-氣象觀測資料（氣溫、濕度、風、當日高低溫）
  O-A0003-001  現在天氣觀測報告（氣象署署屬測站，例如臺北、玉山；抓不到就略過）
  O-A0002-001  自動雨量站-雨量觀測資料（全台一千多個雨量站）

保留最近幾天的整點資料（KEEP_DAYS，預設 3），網頁可以和空氣品質一樣播放逐時變化。
只在出現新的整點時才改寫檔案，避免每次都產生提交。
只用 Python 標準函式庫。
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://opendata.cwa.gov.tw/api/v1/rest/datastore/{}"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "weather.json")
TW = timezone(timedelta(hours=8))


def get(d, *names, default=None):
    """不分大小寫取欄位。"""
    if not isinstance(d, dict):
        return default
    low = {k.lower(): v for k, v in d.items()}
    for n in names:
        if n.lower() in low:
            return low[n.lower()]
    return default


def dig(d, *path):
    for p in path:
        d = get(d, p)
        if d is None:
            return None
    return d


def num(v, rain=False):
    """轉成數字。氣象署用 -99、-999 等負值代表缺測；雨量的 -998 代表這段時間沒有下雨，當作 0。"""
    try:
        f = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    if rain and abs(f + 998) < 0.01:
        return 0
    if f <= -90:
        return None
    if rain and f < 0:
        return None
    return round(f, 1)


def fetch(dataset, key):
    url = API.format(dataset) + "?" + urllib.parse.urlencode({"Authorization": key, "format": "JSON"})
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "weather-map-updater"})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = json.load(r)
    if str(get(body, "success", default="true")).lower() != "true":
        raise RuntimeError(f"{dataset} 回傳失敗：{json.dumps(body, ensure_ascii=False)[:300]}")
    st = dig(body, "records", "Station") or []
    print(f"{dataset}：取得 {len(st)} 站")
    return st


def hour_of(s):
    """ObsTime 轉成所屬的整點。雨量站每 10 分鐘更新一次（例如 15:20），歸到 15:00 這一格；
    同一個小時只保留第一次抓到的資料。"""
    t = str(dig(s, "ObsTime", "DateTime") or "")[:16].replace("T", " ")
    try:
        dt = datetime.strptime(t, "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    return dt.strftime("%Y-%m-%d %H:00")


def geo(s):
    g = get(s, "GeoInfo", default={}) or {}
    lat = lon = None
    for c in get(g, "Coordinates", default=[]) or []:
        if str(get(c, "CoordinateName", default="")).upper() == "WGS84":
            lat, lon = num(get(c, "StationLatitude")), num(get(c, "StationLongitude"))
            try:
                lat, lon = round(float(get(c, "StationLatitude")), 4), round(float(get(c, "StationLongitude")), 4)
            except (TypeError, ValueError):
                lat = lon = None
    if lat is None or not (20 < lat < 27.5 and 116 < lon < 124):
        return None
    return {
        "n": str(get(s, "StationName", default="") or "").strip(),
        "c": str(get(g, "CountyName", default="") or "").strip().replace("台", "臺"),
        "w": str(get(g, "TownName", default="") or "").strip(),
        "lat": lat, "lon": lon,
        "alt": num(get(g, "StationAltitude")),
    }


KEYS = ["n", "c", "w", "lat", "lon", "alt", "k"]


def encode(stations, frames, now):
    """壓縮成精簡格式：測站用編號，氣溫依 tix 順序排成陣列，雨量只列有下雨的站。"""
    ids = list(stations)
    ix = {s: i for i, s in enumerate(ids)}
    tix = [i for i, s in enumerate(ids) if "T" in stations[s]["k"]]
    out_frames = []
    for f in frames:
        o = {"t": f["t"]}
        if f.get("T"):
            o["T"] = [f["T"].get(ids[i]) for i in tix]
        if "R1" in f or "R24" in f:
            o["r"] = 1  # 這個小時有抓到雨量（沒有列出的雨量站＝沒下雨）
        for k in ("R1", "R24"):
            if f.get(k):
                o[k] = {str(ix[s]): v for s, v in f[k].items() if s in ix}
        out_frames.append(o)
    return {
        "source": "CWA",
        "datasets": ["O-A0001-001", "O-A0003-001", "O-A0002-001"],
        "ids": ids,
        "st": [[stations[s].get(k) for k in KEYS] for s in ids],
        "tix": tix,
        "frames": out_frames,
        "now": {str(ix[s]): {k: v for k, v in d.items() if v is not None} for s, d in now.items() if s in ix},
    }


def decode(data):
    if data.get("source") != "CWA" or "ids" not in data:
        return {}, {}
    ids = data["ids"]
    stations = {s: dict(zip(KEYS, v)) for s, v in zip(ids, data["st"])}
    tix = data.get("tix", [])
    frames = {}
    for f in data.get("frames", []):
        o = {"t": f["t"]}
        if f.get("T"):
            o["T"] = {ids[i]: v for i, v in zip(tix, f["T"]) if v is not None}
        if f.get("r") or f.get("R1") or f.get("R24"):
            for k in ("R1", "R24"):
                o[k] = {ids[int(i)]: v for i, v in (f.get(k) or {}).items()}
        frames[f["t"]] = o
    return stations, frames


def main():
    key = os.environ.get("CWA_API_KEY", "").strip()
    if not key:
        sys.exit("沒有設定 CWA_API_KEY（和地震地圖用同一個 GitHub Secret）。")
    keep = int(os.environ.get("KEEP_DAYS", "3") or 3)

    try:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if data.get("source") != "CWA":
        data = {}
    stations, frames = decode(data)  # 站號 → 基本資料；整點 → {"t":..., "T":{站號:氣溫}, "R1":{...}, "R24":{...}}
    old_latest = data.get("latest")
    sig = lambda fr: {(t, bool(f.get("T")), "R1" in f or "R24" in f) for t, f in fr.items()}
    old_sig = sig(frames)

    wx = []
    for ds in ("O-A0001-001", "O-A0003-001"):
        try:
            wx += fetch(ds, key)
        except Exception as e:  # 署屬測站抓不到不影響其他資料
            print(f"{ds} 略過：{e}")
    rain = fetch("O-A0002-001", key)

    now = {}  # 最新整點的詳細資料
    rain_ids = {s for s, v in stations.items() if "R" in v.get("k", "")}
    newest = None
    for s in wx:
        sid, t, g = str(get(s, "StationId", default="")).strip(), hour_of(s), geo(s)
        if not sid or not t or not g:
            continue
        we = get(s, "WeatherElement", default={}) or {}
        temp = num(get(we, "AirTemperature"))
        if temp is None:
            continue
        stations[sid] = {**stations.get(sid, {}), **g}
        fr = frames.setdefault(t, {"t": t})
        fr.setdefault("T", {})[sid] = temp
        newest = max(newest or t, t)
        now.setdefault(t, {})[sid] = {
            "T": temp,
            "RH": num(get(we, "RelativeHumidity")),
            "hi": num(dig(we, "DailyExtreme", "DailyHigh", "TemperatureInfo", "AirTemperature")),
            "lo": num(dig(we, "DailyExtreme", "DailyLow", "TemperatureInfo", "AirTemperature")),
            "ws": num(get(we, "WindSpeed")),
            "wd": num(get(we, "WindDirection")),
            "wx": (lambda w: None if w in ("", "-99", "-999") else w)(str(get(we, "Weather", default="") or "").strip()),
        }
    for s in rain:
        sid, t, g = str(get(s, "StationId", default="")).strip(), hour_of(s), geo(s)
        if not sid or not t or not g:
            continue
        re_ = get(s, "RainfallElement", default={}) or {}
        r1 = num(dig(re_, "Past1hr", "Precipitation"), rain=True)
        r24 = num(dig(re_, "Past24hr", "Precipitation"), rain=True)
        if r1 is None and r24 is None:
            continue
        stations[sid] = {**g, **stations.get(sid, {})}  # 氣象站的資料優先
        rain_ids.add(sid)
        fr = frames.setdefault(t, {"t": t})
        if r1 is not None:
            fr.setdefault("R1", {})[sid] = r1
        if r24 is not None:
            fr.setdefault("R24", {})[sid] = r24
        newest = max(newest or t, t)
        d = now.setdefault(t, {}).setdefault(sid, {})
        d.update({
            "R1": r1, "R24": r24,
            "R3": num(dig(re_, "Past3hr", "Precipitation"), rain=True),
            "R12": num(dig(re_, "Past12hr", "Precipitation"), rain=True),
            "Rd": num(dig(re_, "Now", "Precipitation"), rain=True),
            "R72": num(dig(re_, "Past3days", "Precipitation"), rain=True),
        })

    if not newest:
        print("這次抓到的都不是整點觀測，等下一次。")
        return
    if old_latest and sig(frames) <= old_sig:
        print(f"還沒有新的整點資料（最新仍是 {old_latest}），不更新檔案。")
        return

    cutoff = (datetime.strptime(newest, "%Y-%m-%d %H:%M") - timedelta(days=keep)).strftime("%Y-%m-%d %H:%M")
    fr = []
    for t in sorted(frames):
        if t <= cutoff:
            continue
        f = frames[t]
        # 雨量為 0 的站不寫進去（網頁把雨量站沒列出的當作 0），檔案小很多
        for k in ("R1", "R24"):
            if k in f:
                f[k] = {s: v for s, v in f[k].items() if v}
        fr.append(f)
    temp_ids = set()
    for f in fr:
        temp_ids |= set(f.get("T", {}))
    for s_, v in stations.items():  # k：T＝有氣溫、R＝雨量站（沒列在當小時雨量裡就是 0）
        v["k"] = ("T" if s_ in temp_ids else "") + ("R" if s_ in rain_ids else "")
    used = temp_ids | rain_ids
    out = encode({s: stations[s] for s in sorted(stations) if s in used}, fr, now.get(newest, {}))
    out.update({"updated": datetime.now(TW).strftime("%Y-%m-%d %H:%M"), "latest": newest})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    nT = sum(1 for v in out["st"] if "T" in v[6])
    nR = sum(1 for v in out["st"] if "R" in v[6])
    print(f"最新整點 {newest}：氣溫站 {nT}、雨量站 {nR}，保留 {len(fr)} 個小時。")


if __name__ == "__main__":
    main()
