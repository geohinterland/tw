# 台灣地震互動式地圖（自動更新版）

這個資料夾可以直接放上 GitHub。GitHub Actions 每 10 分鐘會向中央氣象署開放資料平台抓一次「顯著有感地震報告」。有新地震時，它會更新 `data/earthquakes.json`，並重新發布網頁。

還沒設定金鑰前，網頁會先顯示原本的 USGS 範例資料。第一次成功抓到氣象署資料後，就會全部換成氣象署的資料。

## 檔案說明

| 檔案 | 用途 |
|---|---|
| `index.html` | 地圖網頁，開啟時讀取 `data/earthquakes.json`，開著不關的話每 10 分鐘也會自己重新讀取 |
| `data/earthquakes.json` | 地震資料，由 Actions 自動更新 |
| `scripts/update_quakes.py` | 抓氣象署資料的程式，只用 Python 內建功能 |
| `.github/workflows/update-earthquakes.yml` | 排程設定：抓資料、提交、發布網頁 |
| `sat.jpg`、`counties.json`、`d3.min.js`、`topojson-client.min.js` | 衛星底圖、縣市界線和繪圖程式庫 |

## 步驟一：申請氣象署 API 授權碼

1. 到 [中央氣象署開放資料平台](https://opendata.cwa.gov.tw/)，按右上角「登入/註冊」，用 Email 註冊會員並登入。
2. 登入後點「取得授權碼」，把那串 `CWA-` 開頭的授權碼複製起來。
3. 這組授權碼不要貼進任何網頁或檔案裡，只放進步驟三的 GitHub Secret。

## 步驟二：建立 GitHub repo 並上傳檔案

1. 登入 GitHub，到 <https://github.com/new>。
2. Repository name 自己取，例如 `taiwan-earthquake-map`。選 **Public**，因為免費帳號的 GitHub Pages 需要公開 repo。按「Create repository」。
3. 在新 repo 頁面點「uploading an existing file」，把這個資料夾**裡面的所有檔案和資料夾**拖進去，再按「Commit changes」。
4. **檢查 `.github` 資料夾有沒有上傳成功。** 這個資料夾名稱開頭是點，Mac 和 Windows 預設會隱藏它，拖曳時容易漏掉。如果 repo 裡看不到 `.github`，就這樣補上：
   - 點「Add file」→「Create new file」。
   - 檔名欄輸入 `.github/workflows/update-earthquakes.yml`，輸入斜線時會自動變成資料夾。
   - 把本資料夾中同名檔案的內容整個貼上，按「Commit changes」。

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
4. 網址是 `https://你的帳號.github.io/repo名稱/`。在 Settings → Pages 最上方也看得到。

之後就不用管它了：有新的顯著有感地震時，網頁會在大約 10 到 20 分鐘內自動更新。

## 常見問題

**Actions 出現紅色叉叉？** 點進去看錯誤訊息：
- 「找不到 CWA_API_KEY」：Secret 名稱打錯，或還沒設定。
- 「HTTP Error 401」：授權碼錯誤或過期，到氣象署平台重新取得，再更新 Secret。
- 「deploy」步驟失敗：確認步驟四的 Source 選的是 GitHub Actions。

**為什麼沒有剛好每 10 分鐘更新？** GitHub 的排程在尖峰時段常會延遲幾分鐘到十幾分鐘，這是正常的。

**想把小區域有感地震也放進來？** 編輯 `.github/workflows/update-earthquakes.yml`，把 `CWA_DATASETS: "E-A0015-001"` 改成 `CWA_DATASETS: "E-A0015-001,E-A0016-001"`。小區域地震很多，筆數會增加不少。

**想改資料起始日期？** 修改同一個檔案裡的 `START_DATE`。注意氣象署 API 能查到的歷史資料有限。程式會把抓過的地震一直累積在 `data/earthquakes.json`，所以之後的資料不會因為 API 只保留近期資料而消失。

**修改了網頁怎麼更新？** 直接在 GitHub 上編輯 `index.html` 並 commit，會自動重新發布。

**排程停了？** 公開 repo 連續 60 天沒有任何活動時，GitHub 會自動停用排程。這時到 Actions 頁面重新啟用即可。

## 資料與圖資來源

- 地震資料：中央氣象署開放資料平台（E-A0015-001 顯著有感地震報告），規模為芮氏規模 ML。
- 衛星底圖：Esri World Imagery（Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community），以靜態影像供課堂教學使用。
- 縣市界：[taiwan-atlas](https://github.com/dkaoster/taiwan-atlas)（內政部國土測繪中心圖資）。
