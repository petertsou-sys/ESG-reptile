"""
progress_tracker.py
─────────────────────────────────────────────────────────────────
斷點續爬模組：使用 SQLite 記錄每筆 (stock_id, year, report_type)
的爬取狀態，讓爬蟲中斷後可以從斷點繼續，不重複做白工。

狀態說明：
  DONE    - 成功下載（中文版或英文版）
  FAILED  - 下載失敗（可用 --retry-failed 重試）
  SKIPPED - 該年度查無 ESG 報告（公司未申報）
  PARTIAL - 只有中文版或英文版之一成功（另一個查無）
"""
import sqlite3
import logging
from datetime import datetime
from typing import Optional, List, Tuple
from . import config  # type: ignore

logger = logging.getLogger(__name__)

# 允許的狀態值
_VALID_STATUSES = frozenset({'done', 'partial', 'failed', 'skipped'})

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS progress (
    stock_id    TEXT    NOT NULL,
    year        INTEGER NOT NULL,
    report_type TEXT    NOT NULL,
    status      TEXT    NOT NULL,   -- DONE / FAILED / SKIPPED / PARTIAL
    tw_path     TEXT,               -- 中文版本地路徑
    en_path     TEXT,               -- 英文版本地路徑
    updated_at  TEXT    NOT NULL,
    PRIMARY KEY (stock_id, year, report_type)
);
"""


class ProgressTracker:
    """管理 ESG 爬蟲進度的 SQLite 紀錄器
    
    使用持久連線（check_same_thread=False + WAL 模式）降低連線建立開銷；
    所有寫入操作加上 PRAGMA journal_mode=WAL 以支援多讀單寫並行。
    """

    def __init__(self, db_path: str = config.DB_PATH):
        self.db_path = db_path
        # 持久連線，WAL 可讓讀取不阻塞寫入
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_db()

    def _init_db(self):
        self._conn.execute(_CREATE_TABLE_SQL)
        self._conn.commit()

    def close(self):
        """明確關閉連線（程式結束前呼叫或使用 with 語法）"""
        try:
            self._conn.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def is_done(self, stock_id: str, year: int, report_type: str) -> bool:
        """已完成（DONE、PARTIAL 或 SKIPPED）者不需重爬"""
        row = self._conn.execute(
            "SELECT status FROM progress "
            "WHERE stock_id=? AND year=? AND report_type=?",
            (stock_id, year, report_type)
        ).fetchone()
        return row is not None and row[0] in ('done', 'partial', 'skipped')

    def is_recorded(self, stock_id: str, year: int, report_type: str) -> bool:
        """是否有任何紀錄（不管成功失敗）"""
        row = self._conn.execute(
            "SELECT 1 FROM progress "
            "WHERE stock_id=? AND year=? AND report_type=?",
            (stock_id, year, report_type)
        ).fetchone()
        return row is not None

    def mark(self, stock_id: str, year: int, report_type: str,
             status: str, tw_path: Optional[str] = None, en_path: Optional[str] = None):
        """記錄爬取結果"""
        status = status.lower().strip()
        if status not in _VALID_STATUSES:
            logger.warning(f"mark() 收到未知狀態 '{status}'，改為 'failed'")
            status = 'failed'
        now = datetime.now().isoformat(timespec='seconds')
        self._conn.execute(
            "INSERT OR REPLACE INTO progress "
            "(stock_id, year, report_type, status, tw_path, en_path, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (stock_id, year, report_type, status, tw_path, en_path, now)
        )
        self._conn.commit()

    def count_by_status(self, status: Optional[str] = None) -> int:
        if status:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM progress WHERE status=?", (status,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM progress"
            ).fetchone()
        return row[0] if row else 0

    def get_failed(self) -> List[Tuple[str, int, str]]:
        """回傳所有失敗紀錄的清單：list of (stock_id, year, report_type)"""
        rows = self._conn.execute(
            "SELECT stock_id, year, report_type FROM progress WHERE status='failed'"
        ).fetchall()
        return rows

    def print_summary(self):
        """一次 SQL 統計全部狀態，避免多次查詢"""
        rows = self._conn.execute(
            "SELECT status, COUNT(*) FROM progress GROUP BY status"
        ).fetchall()
        counts = {r[0]: r[1] for r in rows}
        total = sum(counts.values())
        done    = counts.get('done', 0)
        partial = counts.get('partial', 0)
        failed  = counts.get('failed', 0)
        skipped = counts.get('skipped', 0)
        logger.info(
            f"[進度摘要] 總計={total} | "
            f"完成={done} | 部分={partial} | 失敗={failed} | 跳過={skipped}"
        )
