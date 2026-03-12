# 台灣上市櫃公司 ESG 永續報告書爬蟲

自動下載全台上市、上櫃、興櫃公司歷年 ESG 永續報告書 PDF，支援中/英文版本，具備斷點續爬與防封鎖機制。

---

## 資料來源
本爬蟲對接台灣證券交易所最新整合的 **[ESG Gen Plus 平台](https://esggenplus.twse.com.tw)** API。
- 支援查詢年份：2016 年至今（ESG 平台僅收錄 2016 年起之資料）。
- 可同時下載「中文版」與「英文版」永續報告書 PDF。

---

## 安裝

```bash
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

---

## 單機執行

### 1. 取得最新股票清單
首次執行或清單過舊時，請先抓取全台上市櫃公司清單：
```bash
python -m src.main --fetch-list
```

### 2. 開始下載所有公司報告
```bash
python -m src.main --all
```

### 其他常用指令

| 指令 | 說明 |
|------|------|
| `python -m src.main --stock 2330` | 下載單一公司（從 2016 年開始） |
| `python -m src.main --stock 2330 --start-year 2022` | 指定起始年份 |
| `python -m src.main --all --limit 5` | 只下載清單前 5 間公司（測試用）|
| `python -m src.main --retry-failed` | 重試先前失敗的項目 |

---

## 自動重試與防封鎖機制

- **智能斷點續爬**：透過 SQLite (`data/processed/esg_progress.sqlite`) 記錄進度。若中斷執行，下次啟動時會自動跳過已成功下載（或確認無報告）的年度。
- **實體檔案驗證**：在發送 API 請求前，會實質檢查 `data/pdfs/...` 底下的檔案是否存在且大於 100KB。若檔案異常，將自動觸發重新下載。
- **雙重下載管道**：透過 TWSE 官方 UUID 下載 PDF，若該 API 異常，會自動備援嘗試解析 `twDocLink` (公司官網) 的直連網址下載。
- **防封鎖延遲 (Tarpit Protection)**：
  - 跨年度查詢：隨機延遲 2~5 秒。
  - 跨公司查詢：隨機延遲 6~12 秒。
  - 若遇連續多次被伺服器阻擋，爬蟲將自動進入深層長時間休眠（10分鐘起算，最長1小時），避免 IP 被徹底封殺。

---

## 目錄結構

```
.
├── src/
│   ├── main.py            # 主程式 CLI 入口
│   ├── config.py          # 設定檔（路徑、延遲秒數）
│   ├── stock_list.py      # 股票清單抓取邏輯
│   ├── esg_downloader.py  # ESG Gen Plus API 下載核心
│   ├── fetcher.py         # 底層 HTTP 請求與防封鎖重試
│   └── progress_tracker.py# SQLite 進度追蹤
├── data/
│   ├── pdfs/              # 下載的 ESG 報告書（依 stock_id 分資料夾）
│   └── processed/
│       ├── esg_progress.sqlite       # 下載進度資料庫
│       └── taiwan_stock_list.csv     # 股票清單
├── requirements.txt
└── README.md
```

---

## 輸出格式

ESG 報告 PDF 存放路徑：`data/pdfs/{stock_id}/{ce_year}/esg_tw.pdf` (或 `esg_en.pdf`)

範例：
- `data/pdfs/2330/2023/esg_tw.pdf` (台積電 2023 年中文版)
- `data/pdfs/2330/2023/esg_en.pdf` (台積電 2023 年英文版)

> **注意：** 為避免 IDE (如 VS Code) 試圖索引大量的 PDF 檔案而拖垮效能，`data/` 資料夾預設會在專案外部（預設 `~/Documents/台灣ESG資料`）。你可以透過設定環境變數 `TAIWAN_ESG_DATA_DIR` 來自訂路徑。
