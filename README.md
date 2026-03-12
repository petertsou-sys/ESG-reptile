# 台灣上市櫃公司 ESG 永續報告書爬蟲

自動下載全台上市、上櫃、興櫃公司歷年 ESG 永續報告書 PDF，支援中/英文版本，具備斷點續爬與防封鎖機制。

---

## 資料來源
本爬蟲對接台灣證券交易所最新整合的 **[ESG Gen Plus 平台](https://esggenplus.twse.com.tw)** API。
- 支援查詢年份：2016 年至今（ESG 平台僅收錄 2016 年起之資料）。
- 可同時下載「中文版」與「英文版」永續報告書 PDF。

---

## 安裝

**請打開終端機，將以下指令「整段複製」後貼上執行，即可自動完成所有設定：**

```bash
# 1. 切換到專案目錄 (如果你的資料夾名稱不同，請自行修改路徑)
cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲

# 2. 建立並啟動虛擬環境、安裝必備套件
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## 單機執行

**以下指令皆已包含「切換目錄」與「啟動虛擬環境」，請直接「整段複製」貼上終端機執行：**

### 1. 取得最新股票清單
首次執行或清單過舊時，請先抓取全台上市櫃公司清單：
```bash
cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && source venv/bin/activate
python -m src.main --fetch-list
```

### 2. 開始下載所有公司報告
```bash
cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && source venv/bin/activate
python -m src.main --all
```

### 其他常用指令

*(執行這些指令前，請確保你已在專案資料夾並啟動 `venv`)*

| 指令 | 說明 |
|------|------|
| `python -m src.main --stock 2330` | 下載單一公司（從 2016 年開始） |
| `python -m src.main --stock 2330 --start-year 2022` | 指定起始年份 |
| `python -m src.main --all --limit 5` | 只下載清單前 5 間公司（測試用）|
| `python -m src.main --retry-failed` | 重試先前失敗的項目 |

### 3. 背景執行與 Log (如果需要關閉終端機繼續跑)
如果你希望這支程式能夠在背景持續下載，**即使關閉終端機也不會中斷**，且把執行畫面存成 Log 檔，請使用 `nohup`：
```bash
cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && source venv/bin/activate
nohup python -m src.main --all > crawler.log 2>&1 &
```
- **關閉終端機**：執行後會出現一段數字 (PID)，這代表它已經在背景執行，你可以放心地關閉終端機。
- **查看進度檔 (Log)**：程式執行的文字會被轉存到 `crawler.log` 檔案裡。你可以隨時回來打開終端機，用這個指令來查看即時進度：
  ```bash
  cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && tail -f crawler.log
  ```
- **停止背景程式**：如果想要強制暫停它，可以先找尋它的 PID (`ps aux | grep python`)，然後使用 `kill <PID>` 來終止。

---

## 多機器 / 分散式執行 (Node 模式)

如果你有多台電腦、或想開多個終端機平行下載，可以使用 **Node 分配模式** 來分散工作量。
專案中已經準備好分割工具與背景啟動腳本，且日誌 (Log) 會自動存在 `logs/` 資料夾內方便除錯。

### 1. 切割任務 (以 5 台為例)
在主電腦的專案目錄下執行：
```bash
cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && source venv/bin/activate
python split_workload.py 5
```
這會把全台所有的上市櫃公司切分成 5 等份，並儲存在 `data/processed/node_1.txt` 到 `node_5.txt` 裡面。

### 2. 在各台電腦啟動對應的 Node
在第 1 台電腦執行 1 號 Node：
```bash
cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && source venv/bin/activate
bash run_node.sh 1
```
在第 2 台電腦執行 2 號 Node：
```bash
cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && source venv/bin/activate
bash run_node.sh 2
```
(以此類推) ... 

- **背景執行**：`run_node.sh` 預設就是用背景執行 (`nohup`) 啟動的，執行後馬上就可以把終端機關掉。
- **查看日誌與除錯**：各節點的執行畫面會自動儲存到 `logs/node_1.log` (依編號改變) 裡面。
  可以直接用以下指令檢查：
  ```bash
  cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲
  bash run_node.sh 1 status  # 查看 1 號節點是否活著，還有最後幾行最新狀況
  tail -f logs/node_1.log    # 即時監看完整除錯資訊
  ```
- **強制停止**：
  ```bash
  cd ~/Desktop/台灣上市櫃公司ESG報告爬蟲 && bash run_node.sh 1 stop
  ```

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
