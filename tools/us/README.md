# 美股優等生：每年 4 月底換股的資料整理程式

這個資料夾產生存股雷達美股頁的兩個檔案：

- `docs/us/index.json`：股票清單、三項條件、回測結果
- `docs/us/fin.json`：每家公司的成長力道（營收、毛利、營業利益）

每天的收盤價不用這裡處理，`crawler/us_prices.py` 會在每日排程裡自動更新。成長力道（`fin.json`）由 `crawler/us_fin.py` 每週從 SEC 重抓一次（結果存在 data 分支的 `us_fin.json`），所以換股時產生的 `fin.json` 只是起始資料；換股上傳新的 `fin.json` 後，之後一週內排程就會接手更新。

## 選股條件

三項全過才入選：

1. 近 5 年 ROE 每年 ≥ 12%
2. 股東回報率（現金股利 ＋ 買回庫藏股）÷ 市值 ≥ 4%
3. 最近一個會計年度營收成長 ≥ 5%

排除金融業（SIC 6000–6799）。選股範圍是「上一個會計年度有財報、公開流通市值前 1,500 大」的公司，另外加入 `data/newl.json` 裡的新上市大型股（只顯示，不評估）。

## 每年換股步驟（4 月底股價出來後，5 月上旬做）

1. **改設定**：`config.py` 的 `YEAR`（例如 2027）和 `END`（抓得到的最新月份）。
2. **抓財報**：在瀏覽器執行 `fetch/sec_frames.js`，得到 `sec_frames.json`、`sec_gp.json`，放進 `raw/`。
3. **抓代號表**：打開 https://www.sec.gov/files/company_tickers_exchange.json 另存成 `raw/company_tickers_exchange.json`。
4. **建資料**：依序執行
   ```
   python make_tickers.py
   python build.py
   python univ.py        # 產生 raw/pairs.json（要抓股價的代號）
   ```
5. **更新新上市股**：把上次換股後上市、市值 ≥ 30 億美元、美國本土、非金融的公司補進 `data/newl.json`（cik、sic、price、mcap_b、ipo、name）；已經滿 5 年財報的移除，讓它正常評估。
6. **抓股價和產業**：
   - `fetch/yahoo_px.js`（TICKERS = pairs.json 的代號 ＋ newl 的代號）→ `raw/px.json`
   - `fetch/sec_submissions.js`（CIKS = univ.json 所有 CIK ＋ newl 的 cik）→ `raw/sic.json`
7. **產生網站資料**：
   ```
   python prep.py
   python mkdata.py      # 會印出每年回測結果
   python build_site.py
   python finalize.py    # 輸出 out/index.json、out/fin.json
   ```
8. **公司特色**：`mkdata.py` 用 `data/hl.json`（中文一句話介紹）和 `zh.py`（中文名稱）。新進名單的公司若沒有介紹，補進 `data/hl.json`。
9. **上傳**：把 `out/index.json`、`out/fin.json` 傳到 `docs/us/`。若回測數字有變，同時更新 `docs/us.js` 說明頁裡的數字（年化報酬、最差一年、和 SPY 比較）。最後手動執行一次「更新資料並發布」。

`raw/` 和 `out/` 是大檔，不放進 GitHub（`.gitignore` 已排除）。

## 檔案說明

| 檔案 | 作用 |
|---|---|
| `config.py` | 換股年份等設定 |
| `make_tickers.py` | 代號表加上「換過 CIK」的公司（`data/alias.json`：新 CIK → 舊 CIK） |
| `build.py` | SEC frames → 每家公司每個會計年度的淨利、權益、營收、股利、買回… |
| `univ.py` | 每年的選股範圍（流通市值前 1,500 大） |
| `prep.py` | 算市值、近 5 年 ROE、配息 |
| `bt.py` | 回測（`mkdata.py` 會呼叫） |
| `mkdata.py` | 今年名單與歷年回測 |
| `build_site.py` | 加入新上市股，產生成長力道資料 |
| `finalize.py` | 整理成網站格式 |
| `ind.py` / `zh.py` | SIC 產業中文名稱 / 公司中文名稱 |
| `fetch/*.js` | 在瀏覽器裡抓資料的程式（雲端環境連不到 SEC、Yahoo，要在瀏覽器裡抓） |

## 修過的問題（不要再犯）

- **會計年度不是 12 月結束的公司會整批不見**：SEC frames 用「日曆年」分組。`build.py` 依會計年度結束日重新編年度：3 月以後結束算當年，1–2 月結束算前一年。沒做這步時 Oracle、Nike、FedEx 等約 94 家消失。
- **市值多了 1000 倍**：有些公司申報的公開流通市值單位錯。`prep.py` 在市值 ÷ 營收 > 100 時反覆除以 1000（沒營收時改用市值 ÷ 淨值 > 1000）。不要用「市值 ÷ 淨值 > 200」，會誤傷高 ROE 公司（MTD、VRSK、UPS）。
- **換過 CIK 的公司**（例如 Exxon 重組）：財報在舊 CIK，代號在新 CIK，用 `data/alias.json` 對應。
- **找不到近期流通市值**：400 天內找不到時放寬到 800 天（例如 AMD）。
- **沒有毛利的公司**：服務業、平台、公用事業（Medpace、Visa…）不申報毛利，成長力道只顯示營業利益和營益率，這是正常的。
- **外國公司（20-F）**：SEC 沒有同格式年報，不納入。
- **2014 年以前不能回測**：XBRL 財報 2009 年才開始強制，要湊滿 5 年 ROE 得等到 2014 年前後。

## 目前結果（2026 年換股）

1,145 檔（含新上市 45 檔），入選 34 檔。2015–2025 回測年化約 17.2%，同期 SPY 17.9%，最差一年 −6.2%。
