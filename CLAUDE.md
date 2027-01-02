# tw-earnings｜台股財報公告追蹤

使用者不是工程師，用繁體中文、白話溝通；條列用 (1)、(2)、(3)。數據不准用假的、不准用猜的。

## 每次動手或回答前先做

1. 先讀 `STATUS.md`（目前狀態與待辦，其他對話做的修改也記在這裡）和 `README.md` 的「已做過的評估」。以 GitHub 最新版為準。
2. 使用者提出新想法或要改規則時，先查以前是否驗證過。
3. 改完把做了什麼寫回 `STATUS.md`；每次驗證不論結果都寫進 README「已做過的評估」。

## 誰在使用這裡的資料（改格式、檔名、路徑前必看）

| 資料 | 使用的網站 | 用途 |
|---|---|---|
| `data/earnings.json` 的 `records`（code、year、quarter、announced、rev、gp、op；年初累計，千元） | `htnvt241/value-line-report` | 「財報圖表」第 3 張圖的即時毛利率、營益率（`js/fin-data.js` 的 liveQuarter），瀏覽器直接讀 main 分支。只能新增欄位；改名或改單位要先改那邊 |

## 這裡依賴的其他網站

- 每家公司旁的柱狀圖示連到 value-line-report：`?view=fin&t=代號`（index.html 的常數 FIN）。
- 歷史財報讀 `htnvt241/tw-stock-data` 的 `data/financials/co/`（fetch_shared.py → data/fin_hist.json，2027-01-02 起）。不要另外新增抓財報的程式。
- 測試：`python -m unittest discover -s tests`
