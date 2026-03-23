"""
esg_downloader.py
─────────────────────────────────────────────────────────────────
從 ESG Gen Plus (esggenplus.twse.com.tw) 下載台灣上市櫃公司
ESG 永續報告書 PDF。

【實際流程】（由 API 實測確認）

Step 1: POST https://esggenplus.twse.com.tw/api/api/MopsSustainReport/data
        Body (JSON): {
          "companyCodeList": ["2330"],
          "year": 2023,
          "industryNameList": [],
          "marketType": 0,          # 0=上市, 1=上櫃
          "industryName": "all",
          "companyCode": "2330"
        }
        → 回傳 JSON，含：
            twFirstReportDownloadId  (中文版 UUID)
            enFirstReportDownloadId  (英文版 UUID)
            twDocLink                (公司官網 PDF 連結，備援用)
            enDocLink                (英文版官網連結，備援用)

Step 2: GET https://esggenplus.twse.com.tw/api/api/MopsSustainReport/data/FileStream?id={UUID}
        → 回傳 PDF 二進位串流

儲存路徑：
  data/pdfs/{stock_id}/{year}/esg_tw.pdf  （中文版）
  data/pdfs/{stock_id}/{year}/esg_en.pdf  （英文版）
"""

import os
import time
import random
import logging
import requests  # type: ignore
import concurrent.futures

from . import config  # type: ignore
from .fetcher import fetcher  # type: ignore

from typing import Optional, Union

logger = logging.getLogger(__name__)

# 空 UUID（API 回傳此值表示該版本不存在）
_EMPTY_UUID = "00000000-0000-0000-0000-000000000000"


class EsgDownloader:
    """從 ESG Gen Plus 查詢並下載 ESG 永續報告書 PDF"""

    # ── 連續失敗冷卻機制 ─────────────────────────────────────────
    _consecutive_failures = 0
    _MAX_CONSECUTIVE_FAILURES = 10
    _BASE_COOLDOWN = 600    # 10 分鐘
    _MAX_COOLDOWN  = 3600   # 最多 1 小時
    _current_cooldown = _BASE_COOLDOWN

    # ── 路徑工具 ──────────────────────────────────────────────────

    @staticmethod
    def get_save_path(stock_id: str, year: int, lang: str = "tw") -> str:
        """回傳儲存路徑（由下載函式建立資料夾）"""
        directory = os.path.join(config.PDF_DIR, str(stock_id), str(year))
        return os.path.join(directory, f"esg_{lang}.pdf")

    @staticmethod
    def is_valid_file(path: str, min_size_kb: int = 100) -> bool:
        """
        檢查 PDF 是否存在且大小合理。
        ESG 報告書通常 > 5 MB，100 KB 以下通常是錯誤頁。
        """
        if not os.path.exists(path):
            return False
        return os.path.getsize(path) >= min_size_kb * 1024

    # ── 冷卻機制 ─────────────────────────────────────────────────

    @classmethod
    def _check_cooldown(cls):
        if cls._consecutive_failures >= cls._MAX_CONSECUTIVE_FAILURES:
            minutes = cls._current_cooldown // 60
            logger.critical(
                f"偵測到連續 {cls._consecutive_failures} 次失敗！"
                f"強制冷卻 {minutes} 分鐘..."
            )
            time.sleep(cls._current_cooldown)
            cls._current_cooldown = min(cls._current_cooldown * 2, cls._MAX_COOLDOWN)
            cls._consecutive_failures = 0
            logger.info("冷卻結束，恢復爬蟲作業。")

    # ── Hard Timeout 安全下載 ─────────────────────────────────────

    @classmethod
    def _safe_download_stream(cls, url: str, save_path: str,
                               max_time: int = 120, **kwargs) -> str:
        """
        以串流方式安全下載檔案，設有硬性超時保護。
        回傳 "SUCCESS" 或 "HTML"（被擋）或 raise TimeoutError/Exception。
        """
        def do_download() -> str:
            with requests.get(url, stream=True, verify=True, **kwargs) as r:
                r.raise_for_status()
                ctype = r.headers.get('Content-Type', '')
                if 'text/html' in ctype.lower():
                    return "HTML"
                # 建立資料夾
                os.makedirs(os.path.dirname(save_path), exist_ok=True)
                with open(save_path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        f.write(chunk)
                return "SUCCESS"

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(do_download)  # type: ignore
            try:
                return future.result(timeout=max_time)
            except concurrent.futures.TimeoutError:
                raise TimeoutError(f"下載串流強制逾時 (>{max_time}s)：{url}")
        return ""

    # ── Step 1：查詢報告 metadata ─────────────────────────────────

    @classmethod
    def query_report(cls, stock_id: str, year: int,
                     market_type: str = '上市') -> Union[dict, bool, None]:
        """
        呼叫 ESG Gen Plus API 查詢指定公司、年度的報告資訊。

        回傳 dict（含 UUID 等欄位）或 None（查無資料）或 False（API 失敗）。
        """
        cls._check_cooldown()

        mt = config.MARKET_TYPE_MAP.get(market_type, 0)
        payload = {
            "companyCodeList": [stock_id],
            "year": year,
            "industryNameList": [],
            "marketType": mt,
            "industryName": "all",
            "companyCode": stock_id,
        }

        resp = fetcher.robust_post_json(config.ESG_API_DATA_URL, payload)
        if resp is None:
            cls._consecutive_failures += 1
            logger.error(f"  [{stock_id}] {year} 年查詢 API 失敗")
            return False

        try:
            data = resp.json()
        except Exception as e:
            cls._consecutive_failures += 1
            logger.error(f"  [{stock_id}] {year} JSON 解析失敗：{e}")
            return False

        if not data.get('success') or not data.get('data'):
            # 查無資料（該公司該年度未申報）
            logger.debug(f"  [{stock_id}] {year} 查無 ESG 報告（{data.get('message', '')}）")
            cls._consecutive_failures = 0
            cls._current_cooldown = cls._BASE_COOLDOWN
            return None

        cls._consecutive_failures = 0
        cls._current_cooldown = cls._BASE_COOLDOWN
        return data['data'][0]  # 傳回第一筆（一公司一年只有一份）

    # ── Step 2：下載單一 PDF ───────────────────────────────────────

    @classmethod
    def _download_by_uuid(cls, uuid: str, save_path: str,
                          fallback_url: Optional[str] = None) -> bool:
        """
        透過 UUID 從 FileStream API 下載 PDF。
        若 FileStream 失敗，嘗試 fallback_url（公司官網直連）。

        回傳 True（成功）/ False（失敗）。
        """
        # ── 主要管道：FileStream API ────────────────────────────
        if uuid and uuid != _EMPTY_UUID:
            file_url = f"{config.ESG_API_FILE_URL}?id={uuid}"
            logger.info(f"  → FileStream: {file_url}")
            for attempt in range(config.RETRY_COUNT):
                cls._check_cooldown()
                try:
                    headers = fetcher.get_headers()
                    result = cls._safe_download_stream(
                        file_url, save_path,
                        max_time=config.PDF_DOWNLOAD_TIMEOUT,
                        headers=headers,
                        timeout=config.PDF_DOWNLOAD_TIMEOUT,
                    )
                    if result == "HTML":
                        logger.warning(f"  FileStream 返回 HTML（被擋），嘗試 {attempt+1}/{config.RETRY_COUNT}")
                        cls._consecutive_failures += 1
                        time.sleep(min(10 * (2 ** attempt) + random.uniform(1, 3), 90))
                        continue
                    # 驗證檔案大小
                    size_kb = os.path.getsize(save_path) / 1024
                    if size_kb < 100:
                        logger.warning(f"  檔案過小 ({size_kb:.0f} KB)，移除並重試")
                        os.remove(save_path)
                        time.sleep(min(10 * (2 ** attempt) + random.uniform(1, 3), 90))
                        continue
                    logger.info(f"  ✓ 下載完成（{size_kb:.0f} KB）：{save_path}")
                    cls._consecutive_failures = 0
                    cls._current_cooldown = cls._BASE_COOLDOWN
                    return True
                except Exception as e:
                    cls._consecutive_failures += 1
                    logger.error(f"  ✗ 下載失敗（嘗試 {attempt+1}/{config.RETRY_COUNT}）：{e}")
                    if os.path.exists(save_path):
                        os.remove(save_path)
                    if attempt < config.RETRY_COUNT - 1:
                        time.sleep(min(10 * (2 ** attempt) + random.uniform(1, 3), 90))

        # ── 備援管道：公司官網直連 ────────────────────────────────
        if fallback_url and fallback_url.strip():
            fallback_url = fallback_url.strip()
            logger.info(f"  → 備援官網連結：{fallback_url}")
            try:
                headers = fetcher.get_headers()
                result = cls._safe_download_stream(
                    fallback_url, save_path,
                    max_time=config.PDF_DOWNLOAD_TIMEOUT,
                    headers=headers,
                    timeout=config.PDF_DOWNLOAD_TIMEOUT,
                )
                if result == "SUCCESS":
                    size_kb = os.path.getsize(save_path) / 1024
                    if size_kb >= 100:
                        logger.info(f"  ✓ 備援下載完成（{size_kb:.0f} KB）：{save_path}")
                        return True
                    else:
                        logger.warning(f"  備援檔案過小 ({size_kb:.0f} KB)，移除")
                        os.remove(save_path)
            except Exception as e:
                logger.error(f"  ✗ 備援下載失敗：{e}")
                if os.path.exists(save_path):
                    os.remove(save_path)

        return False

    # ── 公開主介面 ────────────────────────────────────────────────
    
    @classmethod
    def process_and_enqueue(cls, stock_id: str, year: int, market_type: str, executor, tracker) -> str:
        """
        回傳 'queued', 'done', 'skipped', 'failed'
        """
        logger.info(f"  [{stock_id}] {year} 年 ESG 報告查詢中...")

        tw_path = cls.get_save_path(stock_id, year, 'tw')
        en_path = cls.get_save_path(stock_id, year, 'en')
        tw_exists = cls.is_valid_file(tw_path)
        en_exists = cls.is_valid_file(en_path)

        if tw_exists and en_exists:
            logger.debug(f"  [{stock_id}] {year} 中英文版均已存在，跳過")
            tracker.mark(stock_id, year, 'esg_pdf', 'done', tw_path, en_path)
            return 'done'

        meta = cls.query_report(stock_id, year, market_type)
        if meta is None:
            tracker.mark(stock_id, year, 'esg_pdf', 'skipped', None, None)
            return 'skipped'

        if isinstance(meta, bool):
            tracker.mark(stock_id, year, 'esg_pdf', 'failed', None, None)
            return 'failed'

        tw_uuid     = meta.get('twFirstReportDownloadId', '')
        tw_fallback = meta.get('twDocLink', '')
        en_uuid     = meta.get('enFirstReportDownloadId', '')
        en_fallback = meta.get('enDocLink', '')

        # 若 API 有資料，但全無有效連結
        if not tw_uuid and not en_uuid and not tw_fallback and not en_fallback:
            tracker.mark(stock_id, year, 'esg_pdf', 'skipped', None, None)
            return 'skipped'

        logger.info(f"  [{stock_id}] {year} 已加入背景下載佇列...")
        executor.submit(
            cls._do_download_and_mark, 
            tracker, stock_id, year, 
            tw_uuid, tw_fallback, 
            en_uuid, en_fallback, 
            tw_path, en_path
        )
        return 'queued'

    @classmethod
    def _do_download_and_mark(cls, tracker, stock_id, year, tw_uuid, tw_fallback, en_uuid, en_fallback, tw_path, en_path):
        tw_exists = cls.is_valid_file(tw_path)
        if not tw_exists:
            if tw_uuid and tw_uuid != _EMPTY_UUID:
                logger.info(f"  [{stock_id}] {year} [背景] 下載中文版...")
                tw_ok = cls._download_by_uuid(tw_uuid, tw_path, tw_fallback)
            elif tw_fallback and tw_fallback.strip():
                logger.info(f"  [{stock_id}] {year} [背景] 中文版使用備援...")
                tw_ok = cls._download_by_uuid('', tw_path, tw_fallback)
            else:
                tw_ok = False
        else:
            tw_ok = True

        en_exists = cls.is_valid_file(en_path)
        # 延遲
        if not en_exists and not tw_exists: # only delay if we actually downloaded TW just now
            time.sleep(random.uniform(config.INTRA_COMPANY_MIN_DELAY, config.INTRA_COMPANY_MAX_DELAY))
            
        if not en_exists:
            if en_uuid and en_uuid != _EMPTY_UUID:
                logger.info(f"  [{stock_id}] {year} [背景] 下載英文版...")
                en_ok = cls._download_by_uuid(en_uuid, en_path, en_fallback)
            elif en_fallback and en_fallback.strip():
                logger.info(f"  [{stock_id}] {year} [背景] 英文版使用備援...")
                en_ok = cls._download_by_uuid('', en_path, en_fallback)
            else:
                en_ok = False
        else:
            en_ok = True

        if tw_ok and en_ok:
            status = 'done'
        elif tw_ok or en_ok:
            status = 'partial'
        else:
            status = 'failed'

        tracker.mark(stock_id, year, 'esg_pdf', status, tw_path if tw_ok else None, en_path if en_ok else None)
        logger.info(f"  [{stock_id}] {year} [背景] 處理結束，狀態：{status}")

