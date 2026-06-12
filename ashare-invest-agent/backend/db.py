"""SQLite 存储层：行情/新闻/财务缓存、情绪因子、研报、回测结果。"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from config import DB_PATH

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_bars (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,            -- YYYY-MM-DD
    open REAL, high REAL, low REAL, close REAL,
    volume REAL, amount REAL, pct_chg REAL, turnover REAL,
    PRIMARY KEY (symbol, date)
);
CREATE TABLE IF NOT EXISTS index_bars (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,
    open REAL, high REAL, low REAL, close REAL, volume REAL,
    PRIMARY KEY (symbol, date)
);
CREATE TABLE IF NOT EXISTS news (
    symbol TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT,
    publish_time TEXT NOT NULL,    -- YYYY-MM-DD HH:MM:SS
    source TEXT,
    url TEXT,
    PRIMARY KEY (symbol, title, publish_time)
);
CREATE TABLE IF NOT EXISTS financial_snapshot (
    symbol TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL,
    payload TEXT NOT NULL          -- JSON
);
CREATE TABLE IF NOT EXISTS cache_meta (
    key TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sentiment_daily (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,            -- 新闻发布日（自然日）
    score REAL NOT NULL,           -- -100 ~ +100 当日均值
    n_news INTEGER NOT NULL,
    details TEXT,                  -- JSON: 每条新闻的得分与理由
    llm_model TEXT,
    PRIMARY KEY (symbol, date)
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    name TEXT,
    created_at TEXT NOT NULL,
    rating TEXT,
    target_low REAL, target_high REAL,
    confidence REAL,
    content_md TEXT,
    payload TEXT,                  -- JSON: 各阶段中间产物
    llm_model TEXT
);
CREATE TABLE IF NOT EXISTS backtests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    symbol TEXT NOT NULL,
    strategy TEXT NOT NULL,
    params TEXT,                   -- JSON
    start_date TEXT, end_date TEXT,
    metrics TEXT,                  -- JSON
    equity TEXT                    -- JSON: [{date, value, benchmark}]
);
"""


def get_conn() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = sqlite3.connect(DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        _local.conn = conn
    return conn


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def query(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    cur = get_conn().execute(sql, params)
    return [dict(r) for r in cur.fetchall()]


def query_one(sql: str, params: tuple = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def to_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)
