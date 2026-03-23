"""
main.py
─────────────────────────────────────────────────────────────────
台灣上市櫃公司 ESG 永續報告書 PDF 下載器 — 主程式入口

目標：完整下載所有公司歷年 ESG 報告書 PDF（中/英文合併下載）
輸出：data/pdfs/{stock_id}/{year}/esg_tw.pdf 及 esg_en.pdf

使用方式：
  # 先抓（或更新）全台股票清單
  python -m src.main --fetch-list

  # 下載單一公司（從 2016 年開始）
  python -m src.main --stock 2330

  # 批量下載所有公司
  python -m src.main --all

  # 批量下載，依 limit 限制前 N 間（測試用）
  python -m src.main --all --limit 5

  # 重試所有失敗的項目
  python -m src.main --retry-failed
"""

import os
import time
import random
import argparse
import logging
from typing import Optional
import pandas as pd  # type: ignore
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

from src.stock_list import StockListFetcher  # type: ignore
from src.esg_downloader import EsgDownloader  # type: ignore
from src.progress_tracker import ProgressTracker  # type: ignore
from src import config  # type: ignore

# ── Logging 設定 ───────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger(__name__)

# 固定報告類型字串
REPORT_TYPE = 'esg_pdf'


# ── 下載單一公司在指定年份區間的所有報告 ──────────────────────────

def download_company(stock_id: str, start_year: int, end_year: int,
                     market_type: str, tracker: ProgressTracker,
                     executor: ThreadPoolExecutor, retry_failed: bool = False) -> int:
    """下載單一公司歷年 ESG 報告，回傳實際送出要求或下載檔案的計數（用於防封鎖延遲）"""
    years = list(range(start_year, end_year + 1))
    total = len(years)

    logger.info(
        f"  → {stock_id} [{market_type}] {start_year}～{end_year}，"
        f"共 {total} 個年度"
    )

    executed_actions: int = 0

    for year in years:
        tw_path = EsgDownloader.get_save_path(stock_id, year, 'tw')
        en_path = EsgDownloader.get_save_path(stock_id, year, 'en')

        # 如果不是強制重試失敗項目，且該年度已記錄為 DONE 或 PARTIAL 則跳過
        if not retry_failed and tracker.is_done(stock_id, year, REPORT_TYPE):
            continue

        status = EsgDownloader.process_and_enqueue(stock_id, year, market_type, executor, tracker)

        if status in ('queued', 'done', 'failed'):
            executed_actions = executed_actions + 1  # type: ignore
        elif status == 'skipped':
            # 即使查無資料，也加一小段等待，避免短時間大量擊擊 API
            time.sleep(random.uniform(config.SKIP_MIN_DELAY, config.SKIP_MAX_DELAY))

    logger.info(f"  [{stock_id}] 完成，共 {total} 個年度。")
    return executed_actions


# ── 批量下載所有公司 ──────────────────────────────────────────────

def run_all(stock_df: pd.DataFrame, end_year: int,
            tracker: ProgressTracker, executor: ThreadPoolExecutor, retry_failed: bool,
            limit: Optional[int] = None, node_file: Optional[str] = None):
    """批量下載股票清單中所有公司的 ESG 報告 PDF"""

    if node_file:
        if not os.path.exists(node_file):
            logger.error(f"找不到 Node 分配檔：{node_file}，請先執行 split_workload.py")
            return
        with open(node_file, "r", encoding="utf-8") as f:
            assigned_ids = {line.strip() for line in f if line.strip()}
        stock_df = stock_df[stock_df["stock_id"].isin(list(assigned_ids))].reset_index(drop=True)  # type: ignore
        logger.info(f"[Node 模式] 本機負責 {len(stock_df)} 間公司")

    if limit:
        stock_df = stock_df.head(limit)
        logger.info(f"測試模式：只下載前 {limit} 間公司")

    total = len(stock_df)
    for idx, row in enumerate(stock_df.itertuples(), start=1):
        stock_id    = str(getattr(row, 'stock_id', '')).strip()
        stock_name  = getattr(row, 'stock_name', '')
        market_type = getattr(row, 'market_type', '上市')
        start_year  = config.ESG_START_YEAR  # 均從 2016 開始

        logger.info(
            f"\n{'='*60}\n"
            f"[{idx}/{total}] {stock_id} {stock_name} "
            f"（{market_type}，{start_year}～{end_year}）\n"
            f"{'='*60}"
        )

        action_count = download_company(
            stock_id, start_year, end_year,
            market_type, tracker, executor, retry_failed
        )

        if action_count > 0 and idx < total:
            delay = random.uniform(config.INTER_COMPANY_MIN_DELAY, config.INTER_COMPANY_MAX_DELAY)
            logger.info(f"  [防封鎖] 此公司執行了 {action_count} 次要求，長間隔等待 {delay:.1f} 秒...")
            time.sleep(delay)
        elif idx < total:
            logger.debug(f"  [極速路過] {stock_id} 已完整紀錄，跳過！")

    tracker.print_summary()
    logger.info("全部公司下載作業完成！")


# ── 重試失敗項目 ──────────────────────────────────────────────────

def run_retry_failed(tracker: ProgressTracker, executor: ThreadPoolExecutor, stock_df: Optional[pd.DataFrame]):
    """重試所有標記為 FAILED 的項目"""
    failed_list = tracker.get_failed()
    if not failed_list:
        logger.info("沒有失敗的項目需要重試。")
        return

    logger.info(f"共有 {len(failed_list)} 筆失敗項目，開始逐一重試...")

    market_map = {}
    if stock_df is not None:
        market_map = dict(zip(
            stock_df['stock_id'].astype(str).tolist(),
            stock_df.get('market_type', pd.Series(['上市'] * len(stock_df))).tolist()  # type: ignore
        ))

    for stock_id, year, report_type in failed_list:
        market_type = market_map.get(str(stock_id), '上市')
        delay = random.uniform(config.INTER_COMPANY_MIN_DELAY, config.INTER_COMPANY_MAX_DELAY)
        time.sleep(delay)
        
        EsgDownloader.process_and_enqueue(stock_id, year, market_type, executor, tracker)

    tracker.print_summary()


# ── 主程式 ────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="台灣上市櫃公司歷年 ESG 永續報告書 PDF 下載器",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        '--fetch-list', action='store_true',
        help='（重新）抓取全台股票清單並儲存 CSV'
    )
    parser.add_argument(
        '--stock', type=str,
        help='指定單一股票代號（如：2330）'
    )
    parser.add_argument(
        '--all', action='store_true',
        help='批量下載清單中所有公司'
    )
    parser.add_argument(
        '--limit', type=int, default=None,
        help='配合 --all 使用，只爬前 N 間公司（測試用）'
    )
    parser.add_argument(
        '--start-year', type=int, default=config.ESG_START_YEAR,
        help=f'手動指定起始西元年（預設：{config.ESG_START_YEAR}）'
    )
    parser.add_argument(
        '--end-year', type=int, default=config.CURRENT_YEAR,
        help=f'手動指定結束西元年（預設：{config.CURRENT_YEAR}）'
    )
    parser.add_argument(
        '--retry-failed', action='store_true',
        help='重試所有先前標記為 FAILED 的項目'
    )
    parser.add_argument(
        '--node', type=int, default=None,
        help='指定本機為第幾號（多節點模式，需先執行 split_workload.py）'
    )

    args = parser.parse_args()

    os.makedirs(config.PDF_DIR, exist_ok=True)
    os.makedirs(config.PROCESSED_DIR, exist_ok=True)

    with ProgressTracker(db_path=config.DB_PATH) as tracker:
        with ThreadPoolExecutor(max_workers=config.DOWNLOAD_WORKERS) as executor:

            if args.fetch_list:
                logger.info("開始抓取全台股票清單...")
                StockListFetcher.fetch_all_stocks()

            stock_df = None
            if args.retry_failed or args.all or args.stock:
                stock_df = StockListFetcher.load_stock_list()

            if args.retry_failed:
                run_retry_failed(tracker, executor, stock_df)
                return

            if args.stock:
                start_year  = args.start_year
                market_type = '上市'
                if stock_df is not None:
                    row = stock_df[stock_df['stock_id'] == args.stock]
                    if not row.empty:
                        if 'market_type' in row.columns:
                            market_type = str(row.iloc[0]['market_type'])
                    else:
                        logger.warning(f"清單中找不到 {args.stock}，使用預設值。")

                download_company(
                    args.stock, start_year, args.end_year,
                    market_type, tracker, executor, retry_failed=args.retry_failed
                )
                tracker.print_summary()
                return

            if args.all:
                if stock_df is None or stock_df.empty:
                    logger.error("無法載入股票清單，請先執行 --fetch-list。")
                    return

                node_file = None
                if args.node is not None:
                    node_file = os.path.join(config.PROCESSED_DIR, f"node_{args.node}.txt")

                run_all(
                    stock_df     = stock_df,
                    end_year     = args.end_year,
                    tracker      = tracker,
                    executor     = executor,
                    retry_failed = args.retry_failed,
                    limit        = args.limit,
                    node_file    = node_file,
                )
                return

            parser.print_help()


if __name__ == "__main__":
    main()
