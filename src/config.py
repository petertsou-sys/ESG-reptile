import os
import datetime

# ── 目錄設定 ──────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ⚠️  資料目錄刻意放在專案資料夾「外部」，
#     避免 VS Code / AI 助理索引大量 PDF 而消耗 token。
#     若需改路徑，設定環境變數 TAIWAN_ESG_DATA_DIR 即可覆蓋。
#     例如：export TAIWAN_ESG_DATA_DIR=/Volumes/ExternalDisk/台灣ESG資料
DATA_DIR = os.environ.get(
    "TAIWAN_ESG_DATA_DIR",
    os.path.join(os.path.expanduser("~"), "Documents", "台灣ESG資料")
)
PDF_DIR       = os.path.join(DATA_DIR, "pdfs")       # ESG PDF 存放根目錄
PROCESSED_DIR = os.path.join(DATA_DIR, "processed")  # CSV / SQLite

# 確保資料夾存在
os.makedirs(PDF_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)

# 日誌資料夾 (預設放在專案目錄下的 logs)
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

# SQLite 進度追蹤資料庫
DB_PATH = os.path.join(PROCESSED_DIR, "esg_progress.sqlite")

# 股票清單 CSV 路徑
STOCK_LIST_CSV = os.path.join(PROCESSED_DIR, "taiwan_stock_list.csv")

# ── 年份設定 ──────────────────────────────────────────────
CURRENT_YEAR = datetime.datetime.now().year

# ESG Gen Plus 平台最早收錄年份（2016年以前資料不完整）
ESG_START_YEAR = 2020

# ── 抓取設定 ──────────────────────────────────────────────
RETRY_COUNT = 5

# 同一公司的跨年度之間延遲
INTRA_COMPANY_MIN_DELAY = 2.0
INTRA_COMPANY_MAX_DELAY = 5.0

# 跨公司之間延遲（主要封鎖風險點）
INTER_COMPANY_MIN_DELAY = 6.0
INTER_COMPANY_MAX_DELAY = 12.0

# 查無資料時的短暫緩衝延遲
SKIP_MIN_DELAY = 1.5
SKIP_MAX_DELAY = 3.0

# PDF 下載逾時（秒）：ESG 報告書可能很大，給足夠時間
PDF_DOWNLOAD_TIMEOUT = 180

# ── ESG Gen Plus API ──────────────────────────────────────
ESG_API_BASE_URL    = "https://esggenplus.twse.com.tw"
ESG_API_DATA_URL    = f"{ESG_API_BASE_URL}/api/api/MopsSustainReport/data"
ESG_API_FILE_URL    = f"{ESG_API_BASE_URL}/api/api/MopsSustainReport/data/FileStream"

# ISIN 頁面（抓股票清單用）
ISIN_BASE_URL = "https://isin.twse.com.tw/isin/C_public.jsp?strMode={}"

# ── marketType 對應 ──────────────────────────────────────
# ESG Gen Plus API 的 marketType 參數
MARKET_TYPE_MAP = {
    '上市': 0,
    '上櫃': 1,
    '興櫃': 0,  # 興櫃歸入 marketType=0（視同上市）
}

# ── User-Agent 清單（隨機挑選以偽裝成不同瀏覽器）─────────────
USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0",
]
