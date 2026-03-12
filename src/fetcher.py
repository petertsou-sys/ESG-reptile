import time
import random
import requests  # type: ignore
import logging
from . import config  # type: ignore
from typing import Optional
import urllib3  # type: ignore

# 關閉不安全請求警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)


class fetcher:
    """提供共用的 HTTP 發送功能，內建防封鎖(延遲)與失敗重試機制"""

    # 建立一個全局的 Session 來維持 Cookies
    _session = requests.Session()

    @staticmethod
    def get_headers(origin: str = "https://esggenplus.twse.com.tw"):
        """產生隨機 User-Agent 的 Headers"""
        return {
            "User-Agent": random.choice(config.USER_AGENTS),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.5",
            "Connection": "keep-alive",
            "Content-Type": "application/json",
            "Origin": origin,
            "Referer": origin + "/",
        }

    @staticmethod
    def sleep_randomly(min_s: Optional[float] = None, max_s: Optional[float] = None):
        """隨機睡眠以避免存取過快"""
        _min = min_s if min_s is not None else config.INTER_COMPANY_MIN_DELAY
        _max = max_s if max_s is not None else config.INTER_COMPANY_MAX_DELAY
        delay = random.uniform(_min, _max)
        time.sleep(delay)

    @classmethod
    def robust_post_json(cls, url, payload: dict, max_retries=config.RETRY_COUNT):
        """強化版 POST JSON 請求，失敗自動等待與重試"""
        for count in range(max_retries):
            if count > 0:
                cls.sleep_randomly()
            headers = cls.get_headers()
            try:
                response = requests.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=20,
                    verify=True,
                )
                response.raise_for_status()
                return response
            except requests.RequestException as e:
                logger.error(f"POST 失敗 {url} (嘗試 {count+1}/{max_retries}): {e}")
                time.sleep(5)

        logger.error(f"POST {url} 達到最大重試次數，請求失敗。")
        return None

    @classmethod
    def robust_get(cls, url, params=None, max_retries=config.RETRY_COUNT, stream=False, headers=None):
        """強化版 GET 請求，遭遇失敗會自動等待與重試"""
        for count in range(max_retries):
            if count > 0:
                cls.sleep_randomly()
            _headers = headers if headers else cls.get_headers()
            try:
                response = requests.get(
                    url,
                    headers=_headers,
                    params=params,
                    timeout=30,
                    verify=True,
                    stream=stream,
                )
                response.raise_for_status()
                return response
            except requests.RequestException as e:
                logger.error(f"GET 失敗 {url} (嘗試 {count+1}/{max_retries}): {e}")
                time.sleep(5)

        logger.error(f"GET {url} 達到最大重試次數，請求失敗。")
        return None
