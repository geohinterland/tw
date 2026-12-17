# 台灣空氣品質互動式地圖（自動更新版）

這張地圖放在 `tw` repo 的 `air/` 資料夾，和地震地圖並列。GitHub Actions 每 30 分鐘向環境部「環境資料開放平臺」檢查一次「空氣品質指標(AQI)」（資料集代碼 `aqx_p_432`，全台 80 多個監測站，每小時發布一次），有新的一小時就更新 `data/aqi.json`，並重新發布整個 repo 的網頁。網頁保留最近 3 天的逐時資料，可以按 ▶ 播放變化。

還沒設定金鑰前，網頁會顯示**示意資料**（黃色提示框會說明），測站位置為約略位置、數值為虛構。第一次成功抓到環境部資料後，就會全部換成真實資料，提示框也會消失。

## 配色標準

依環境部空氣品質指標（AQI）的六個等級上色。這六級的數值區間和顏色與美國環保署（US EPA）的 AQI 相同，是國際上最常見的配色。

| AQI | 狀態 | 顏色 | 色碼 |
|---|---|---|---|
| 0–50 | 良好 | 綠 | `#00E400` |
| 51–100 | 普通 | 黃 | `#FFFF00` |
| 101–150 | 對敏感族群不健康 | 橘 | `#FF7E00` |
| 151–200 | 對所有族群不健康 | 紅 | `#FF0000` |
| 201–300 | 非常不健康 | 紫 | `#8F3F97` |
| 301–500 | 危害 | 褐紅 | `#7E0023` |

測站維護中或沒有數值時以灰色表示。

## 網頁功能

- **測站**：每個圓點是一個監測站，可勾選「在測站上顯示 AQI 數值」。
- **分布面**：用反距離加權法（IDW）從測站數值推估全島的 AQI 分布，並裁切到陸地。這是估計值，山區測站少，誤差較大，適合上課討論「內插」的限制。
- **縣市平均**：同一縣市所有測站的 AQI 平均後上色，點縣市可看各站數值。
- **風向**：勾選後在測站上畫箭頭（指向風吹去的方向），可搭配季風、背風面污染累積等主題。
- **時間軸**：拖曳或按 ▶ 播放最近 3 天的逐時變化。
- 點測站可看 PM2.5、PM10、臭氧、二氧化氮、二氧化硫、一氧化碳、風速風向，以及這個測站最近 3 天的 AQI 折線圖和環境部的活動建議。

## repo 的結構

```
tw/
├── .github/workflows/
│   ├── update-earthquakes.yml   ← 地震（這次有小修改，請一起更新）
│   └── update-air.yml           ← 新增：空氣品質
├── index.html                   ← 首頁，已加上空氣品質地圖的連結
├── earthquake/
└── air/                         ← 新增
    ├── index.html
    ├── data/aqi.json            ← 由 Actions 自動更新
    ├── scripts/update_aqi.py    ← 抓環境部資料，只用 Python 內建功能
    ├── sat.jpg、counties.json、d3.min.js、topojson-client.min.js
    └── README.md（本說明）
```

`update-earthquakes.yml` 這次加了兩個小地方：兩個流程發布網頁時會排隊、不會同時發布而互相衝突；推送資料前會先合併對方剛推的資料。

## 步驟一：申請環境部 API 金鑰

1. 到 [環境部環境資料開放平臺](https://data.moenv.gov.tw/)，按右上角「登入」，註冊會員並登入。
2. 登入後到會員專區申請「API 金鑰（api_key）」，把那串金鑰複製起來。
3. 金鑰不要貼進任何網頁或檔案裡，只放進步驟三的 GitHub Secret。

## 步驟二：上傳檔案

1. 打開 repo 首頁（最外層），點「Add file」→「Upload files」。
2. 把壓縮檔裡的 `air` 資料夾和最外層的 `index.html` 一起拖進去，按「Commit changes」。同名的 `index.html` 會被覆蓋，這是正常的。
3. 進到 repo 的 `.github/workflows/` 資料夾，同樣用「Add file」→「Upload files」，把壓縮檔裡 `.github/workflows/` 的兩個檔案（`update-air.yml`、`update-earthquakes.yml`）拖進去，按「Commit changes」。
   - 如果看不到 `.github` 資料夾（Mac、Windows 預設會隱藏點開頭的資料夾），就在 repo 的 `.github/workflows/` 裡點「Add file」→「Create new file」，檔名輸入 `update-air.yml`，把檔案內容貼上。`update-earthquakes.yml` 則是點開後按鉛筆圖示，整個內容換成新版。

## 步驟三：把金鑰存成 GitHub Secret

1. repo 的「Settings」→ 左側「Secrets and variables」→「Actions」。
2. 按「New repository secret」，Name 填 `MOENV_API_KEY`，Secret 貼上步驟一的金鑰，按「Add secret」。

## 步驟四：手動跑第一次

1. 到 repo 的「Actions」分頁，左側點「更新空氣品質資料並發布網頁」。
2. 按右側「Run workflow」→「Run workflow」。
3. 約 1–2 分鐘後兩個步驟都打勾，打開 `https://你的帳號.github.io/tw/air/` 就會看到環境部的即時資料。之後每 30 分鐘自動檢查一次。

剛設定好時時間軸只有 1 個小時，之後每小時多一格，3 天後就有完整的 72 小時。

## 常見問題

- **Actions 顯示「沒有設定 MOENV_API_KEY」**：步驟三的 Secret 名稱要完全一樣，全部大寫。
- **顯示 HTTP 401 / 403**：金鑰錯誤或過期，到環境部平臺重新取得後更新 Secret。
- **想保留更多天**：把 `update-air.yml` 裡的 `KEEP_DAYS: "3"` 改大，例如 `"7"`。檔案會變大（7 天約 1 MB），手機開啟會慢一點。
- **GitHub 排程常延遲**：GitHub 的排程不保證準時，偶爾會晚 10–30 分鐘，屬正常現象。

## 資料來源

- 空氣品質：環境部環境資料開放平臺「空氣品質指標(AQI)」`aqx_p_432`（政府資料開放授權條款第 1 版）。
- 底圖與縣市界：與地震地圖相同。
