# 台灣地震互動式地圖（自動更新版）

這套檔案是給 `tw` 這種「一個 repo 放很多主題」的結構用的，地震地圖放在 `earthquake/` 資料夾。GitHub Actions 每 10 分鐘會向中央氣象署開放資料平台抓一次地震報告，包括「顯著有感地震報告」和「小區域有感地震報告」，也就是氣象署發布的全部地震報告。網頁上可以依年份和規模篩選。有新地震時，它會更新 `data/earthquakes.json`，並重新發布整個 repo 的網頁。

還沒設定金鑰前，網頁會先顯示原本的 USGS 範例資料。第一次成功抓到氣象署資料後，就會全部換成氣象署的資料。

## repo 的結構

```
tw/                                  ← repo 最外層
├── .github/
│   └── workflows/
│       └── update-earthquakes.yml   ← 一定要放在最外層，不能放進 earthquake/
├── index.html                       ← 網站首頁（列出各主題的連結，可自行增加）
└── earthquake/                      ← 地震地圖
    ├── index.html
    ├── data/earthquakes.json
    ├── scripts/update_quakes.py
    ├── sat.jpg、counties.json、d3.min.js、topojson-client.min.js
    └── README.md（本說明）
```

GitHub 只會讀取 repo 最外層 `.github/workflows/` 裡的設定檔。放在子資料夾裡的 `.github` 會被忽略，Actions 頁面就看不到這個工作流程。

之後要加其他台灣主題，就在最外層新增資料夾，例如 `tw/rivers/`，再到最外層的 `index.html` 加一行連結。所有資料夾會一起發布。

## 檔案說明

| 檔案 | 用途 |
|---|---|
| `earthquake/index.html` | 地圖網頁，開啟時讀取 `data/earthquakes.json`，開著不關的話每 10 分鐘也會自己重新讀取 |
| `earthquake/data/earthquakes.json` | 地震資料，由 Actions 自動更新 |
| `earthquake/scripts/update_quakes.py` | 抓氣象署資料的程式，只用 Python 內建功能 |
| `.github/workflows/update-earthquakes.yml`（最外層） | 排程設定：抓資料、提交、發布整個 repo |
| `index.html`（最外層） | 網站首頁，連到各主題 |
| `earthquake/` 裡的 `sat.jpg`、`counties.json`、`d3.min.js`、`topojson-client.min.js` | 衛星底圖、縣市界線和繪圖程式庫 |

## 步驟一：申請氣象署 API 授權碼

1. 到 [中央氣象署開放資料平台](https://opendata.cwa.gov.tw/)，按右上角「登入/註冊」，用 Email 註冊會員並登入。
2. 登入後點「取得授權碼」，把那串 `CWA-` 開頭的授權碼複製起來。
3. 這組授權碼不要貼進任何網頁或檔案裡，只放進步驟三的 GitHub Secret。

## 步驟二：建立 GitHub repo 並上傳檔案

1. 登入 GitHub，到 <https://github.com/new>。Repository name 例如 `tw`，選 **Public**，因為免費帳號的 GitHub Pages 需要公開 repo。按「Create repository」。已經建好 repo 就跳過這步。
2. 在 repo 首頁（最外層）點「Add file」→「Upload files」，把壓縮檔解開後**最外層的所有東西**（`.github`、`index.html`、`earthquake`）一起拖進去，再按「Commit changes」。
3. **檢查 repo 最外層有沒有 `.github` 資料夾。** 這個資料夾名稱開頭是點，Mac 和 Windows 預設會隱藏它，拖曳時容易漏掉。如果 repo 裡看不到 `.github`，就這樣補上：
   - 點「Add file」→「Create new file」。
   - 先回到 repo 最外層，再點「Add file」。檔名欄輸入 `.github/workflows/update-earthquakes.yml`，輸入斜線時會自動變成資料夾。
   - 把壓縮檔裡 `.github/workflows/update-earthquakes.yml` 的內容整個貼上，按「Commit changes」。

## 步驟三：把授權碼存成 Secret

1. 在 repo 頁面點上方的 **Settings**。
2. 左側選 **Secrets and variables** → **Actions**。
3. 按 **New repository secret**。
   - Name：`CWA_API_KEY`，要一字不差。
   - Secret：貼上步驟一的授權碼。
4. 按 **Add secret**。

Secret 存好之後，連你自己都看不到內容。網頁上也不會出現，所以公開 repo 也安全。

## 步驟四：開啟 GitHub Pages

1. 在 **Settings** 左側選 **Pages**。
2. 「Build and deployment」底下的 **Source** 選 **GitHub Actions**。不要選 Deploy from a branch。

## 步驟五：第一次手動執行

1. 點 repo 上方的 **Actions**。如果出現啟用 workflow 的提示，按綠色按鈕同意。
2. 左側點「更新地震資料並發布網頁」，右邊按 **Run workflow** → **Run workflow**。
3. 等一到兩分鐘，看到綠色勾勾就完成了。
4. 地震地圖網址是 `https://你的帳號.github.io/tw/earthquake/`，網站首頁是 `https://你的帳號.github.io/tw/`。

之後就不用管它了：有新的地震報告時，網頁會在大約 10 到 20 分鐘內自動更新。

## 常見問題

**Actions 出現紅色叉叉？** 點進去看錯誤訊息：
- 「找不到 CWA_API_KEY」：Secret 名稱打錯，或還沒設定。
- 「HTTP Error 401」：授權碼錯誤或過期，到氣象署平台重新取得，再更新 Secret。
- 「deploy」步驟失敗：確認步驟四的 Source 選的是 GitHub Actions。

**Actions 頁面看不到「更新地震資料並發布網頁」？** 代表 `.github/workflows/update-earthquakes.yml` 不在 repo 最外層。打開這個檔案確認網址是 `…/tw/blob/main/.github/workflows/update-earthquakes.yml`，而不是 `…/tw/blob/main/earthquake/.github/…`。

**為什麼沒有剛好每 10 分鐘更新？** GitHub 的排程在尖峰時段常會延遲幾分鐘到十幾分鐘，這是正常的。

**只想顯示顯著有感地震？** 編輯最外層的 `.github/workflows/update-earthquakes.yml`，把 `CWA_DATASETS: "E-A0015-001,E-A0016-001"` 改成 `CWA_DATASETS: "E-A0015-001"`。之後在 Actions 手動執行一次，舊資料不會自動刪除。要重來的話，先把 `earthquake/data/earthquakes.json` 的 `"source":"CWA"` 改成 `"source":"USGS"` 再執行。

**年份選單能選到多早？** 程式第一次執行時，會從 `START_DATE`（預設 2015-01-01）開始分頁抓取。不過實際能拿到多早的資料，要看氣象署 API 保留多久。之後每次只抓最近幾天，抓過的地震會一直累積在 `earthquake/data/earthquakes.json`，所以年份選單會隨時間越來越完整。

**修改了網頁怎麼更新？** 直接在 GitHub 上編輯檔案並 commit，整個 repo 會自動重新發布，包括之後新增的其他主題資料夾。

**排程停了？** 公開 repo 連續 60 天沒有任何活動時，GitHub 會自動停用排程。這時到 Actions 頁面重新啟用即可。

## 資料與圖資來源

- 地震資料：中央氣象署開放資料平台（E-A0015-001 顯著有感地震報告、E-A0016-001 小區域有感地震報告），規模為芮氏規模 ML。
- 衛星底圖：Esri World Imagery（Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community），以靜態影像供課堂教學使用。
- 縣市界：[taiwan-atlas](https://github.com/dkaoster/taiwan-atlas)（內政部國土測繪中心圖資）。
