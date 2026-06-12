"""AkShare 数据适配器 + SQLite 缓存。

设计原则（对应协作铁律 12/17）：
- 每类数据主接口 + 备用接口 fallback，全部失败时抛 DataFetchError 显式报错，绝不静默返回空数据；
- 当日已抓取过的数据走 SQLite 缓存，避免重复请求第三方接口；
- 所有日期统一为字符串 YYYY-MM-DD。
"""
from __future__ import annotations

import logging
from datetime import datetime, date

import pandas as pd

from db import get_conn, tx, query, query_one, to_json

logger = logging.getLogger(__name__)

BENCHMARK_SYMBOL = "000300"  # 沪深300


class DataFetchError(RuntimeError):
    """所有数据接口（含 fallback）均失败。"""


def _today() -> str:
    return date.today().isoformat()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cache_fresh(key: str) -> bool:
    row = query_one("SELECT fetched_at FROM cache_meta WHERE key=?", (key,))
    return bool(row) and row["fetched_at"][:10] == _today()


def _touch_cache(conn, key: str) -> None:
    conn.execute(
        "INSERT INTO cache_meta(key, fetched_at) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET fetched_at=excluded.fetched_at",
        (key, _now()),
    )


def _norm_date(s) -> str:
    return pd.Timestamp(s).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- 日线行情

def _fetch_bars_em(symbol: str, start: str, end: str) -> pd.DataFrame:
    """主接口：东财，前复权日线。"""
    import akshare as ak

    df = ak.stock_zh_a_hist(
        symbol=symbol, period="daily",
        start_date=start.replace("-", ""), end_date=end.replace("-", ""),
        adjust="qfq",
    )
    if df is None or df.empty:
        raise DataFetchError(f"stock_zh_a_hist 返回空: {symbol}")
    df = df.rename(columns={
        "日期": "date", "开盘": "open", "最高": "high", "最低": "low",
        "收盘": "close", "成交量": "volume", "成交额": "amount",
        "涨跌幅": "pct_chg", "换手率": "turnover",
    })
    return df[["date", "open", "high", "low", "close", "volume", "amount", "pct_chg", "turnover"]]


def _fetch_bars_sina(symbol: str, start: str, end: str) -> pd.DataFrame:
    """备用接口：新浪，前复权日线。"""
    import akshare as ak

    prefix = "sh" if symbol.startswith(("6", "9", "5")) else ("bj" if symbol.startswith(("4", "8")) else "sz")
    df = ak.stock_zh_a_daily(symbol=f"{prefix}{symbol}", adjust="qfq")
    if df is None or df.empty:
        raise DataFetchError(f"stock_zh_a_daily 返回空: {symbol}")
    df = df.reset_index() if "date" not in df.columns else df
    df["date"] = df["date"].map(_norm_date)
    df = df[(df["date"] >= start) & (df["date"] <= end)].copy()
    df["amount"] = df.get("amount", pd.Series(dtype=float))
    df["pct_chg"] = df["close"].pct_change() * 100
    df["turnover"] = None
    return df[["date", "open", "high", "low", "close", "volume", "amount", "pct_chg", "turnover"]]


def get_daily_bars(symbol: str, start: str, end: str, force: bool = False) -> pd.DataFrame:
    """获取前复权日线（带缓存）。返回按日期升序的 DataFrame。"""
    key = f"bars:{symbol}:{start}:{end}"
    if force or not _cache_fresh(key):
        errors = []
        for fetch in (_fetch_bars_em, _fetch_bars_sina):
            try:
                df = fetch(symbol, start, end)
                break
            except Exception as e:  # noqa: BLE001 - 收集后统一上抛
                errors.append(f"{fetch.__name__}: {e}")
                logger.warning("行情接口失败 %s", errors[-1])
        else:
            raise DataFetchError(f"行情获取失败 {symbol}: {'; '.join(errors)}")
        with tx() as conn:
            for _, r in df.iterrows():
                conn.execute(
                    "INSERT OR REPLACE INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (symbol, _norm_date(r["date"]), r["open"], r["high"], r["low"],
                     r["close"], r["volume"], r.get("amount"), r.get("pct_chg"), r.get("turnover")),
                )
            _touch_cache(conn, key)
    rows = query(
        "SELECT * FROM daily_bars WHERE symbol=? AND date BETWEEN ? AND ? ORDER BY date",
        (symbol, start, end),
    )
    if not rows:
        raise DataFetchError(f"行情数据为空: {symbol} {start}~{end}（可能停牌/退市/代码错误）")
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 指数基准

def _fetch_index_em(symbol: str, start: str, end: str) -> pd.DataFrame:
    import akshare as ak

    df = ak.index_zh_a_hist(
        symbol=symbol, period="daily",
        start_date=start.replace("-", ""), end_date=end.replace("-", ""),
    )
    if df is None or df.empty:
        raise DataFetchError(f"index_zh_a_hist 返回空: {symbol}")
    df = df.rename(columns={
        "日期": "date", "开盘": "open", "最高": "high", "最低": "low",
        "收盘": "close", "成交量": "volume",
    })
    return df[["date", "open", "high", "low", "close", "volume"]]


def _fetch_index_sina(symbol: str, start: str, end: str) -> pd.DataFrame:
    import akshare as ak

    df = ak.stock_zh_index_daily(symbol=f"sh{symbol}")
    if df is None or df.empty:
        raise DataFetchError(f"stock_zh_index_daily 返回空: {symbol}")
    df["date"] = df["date"].map(_norm_date)
    return df[(df["date"] >= start) & (df["date"] <= end)][["date", "open", "high", "low", "close", "volume"]]


def get_index_bars(start: str, end: str, symbol: str = BENCHMARK_SYMBOL, force: bool = False) -> pd.DataFrame:
    key = f"index:{symbol}:{start}:{end}"
    if force or not _cache_fresh(key):
        errors = []
        for fetch in (_fetch_index_em, _fetch_index_sina):
            try:
                df = fetch(symbol, start, end)
                break
            except Exception as e:  # noqa: BLE001
                errors.append(f"{fetch.__name__}: {e}")
                logger.warning("指数接口失败 %s", errors[-1])
        else:
            raise DataFetchError(f"指数获取失败 {symbol}: {'; '.join(errors)}")
        with tx() as conn:
            for _, r in df.iterrows():
                conn.execute(
                    "INSERT OR REPLACE INTO index_bars VALUES(?,?,?,?,?,?,?)",
                    (symbol, _norm_date(r["date"]), r["open"], r["high"], r["low"], r["close"], r["volume"]),
                )
            _touch_cache(conn, key)
    rows = query(
        "SELECT * FROM index_bars WHERE symbol=? AND date BETWEEN ? AND ? ORDER BY date",
        (symbol, start, end),
    )
    if not rows:
        raise DataFetchError(f"指数数据为空: {symbol} {start}~{end}")
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 个股新闻

def get_news(symbol: str, force: bool = False) -> list[dict]:
    """东财个股新闻（近100条），按发布时间倒序。"""
    key = f"news:{symbol}"
    if force or not _cache_fresh(key):
        import akshare as ak

        try:
            df = ak.stock_news_em(symbol=symbol)
        except Exception as e:  # noqa: BLE001
            raise DataFetchError(f"新闻获取失败 {symbol}: {e}") from e
        if df is None or df.empty:
            raise DataFetchError(f"stock_news_em 返回空: {symbol}")
        with tx() as conn:
            for _, r in df.iterrows():
                conn.execute(
                    "INSERT OR REPLACE INTO news VALUES(?,?,?,?,?,?)",
                    (symbol, str(r.get("新闻标题", "")).strip(),
                     str(r.get("新闻内容", "")).strip(),
                     str(r.get("发布时间", "")).strip(),
                     str(r.get("文章来源", "")).strip(),
                     str(r.get("新闻链接", "")).strip()),
                )
            _touch_cache(conn, key)
    return query(
        "SELECT * FROM news WHERE symbol=? ORDER BY publish_time DESC", (symbol,)
    )


# ---------------------------------------------------------------- 财务/估值快照

def _fetch_name_sina(symbol: str) -> str:
    """备用：新浪行情接口取股票名称（东财个股信息接口偶发字段变更/风控失败）。"""
    import httpx

    prefix = "sh" if symbol.startswith(("6", "9", "5")) else ("bj" if symbol.startswith(("4", "8")) else "sz")
    r = httpx.get(
        f"https://hq.sinajs.cn/list={prefix}{symbol}",
        headers={"Referer": "https://finance.sina.com.cn"}, timeout=15,
    )
    r.raise_for_status()
    name = r.text.split('"')[1].split(",")[0].strip()
    if not name:
        raise DataFetchError(f"新浪接口未返回名称: {symbol}")
    return name


def get_financial_snapshot(symbol: str, force: bool = False) -> dict:
    """汇总多个接口的基本面快照：基本信息、估值（PE/PB）、财务指标（ROE/增速）。

    各子项独立失败容忍（部分缺失仍可用），但全部失败时抛错。
    """
    key = f"fin:{symbol}"
    cached = query_one("SELECT * FROM financial_snapshot WHERE symbol=?", (symbol,))
    if cached and not force and _cache_fresh(key):
        import json

        return json.loads(cached["payload"])

    import akshare as ak

    snapshot: dict = {"symbol": symbol, "fetched_at": _now(), "errors": {}}

    try:  # 基本信息：名称/行业/市值（东财）
        info = ak.stock_individual_info_em(symbol=symbol)
        snapshot["basic"] = dict(zip(info["item"], info["value"]))
    except Exception as e:  # noqa: BLE001
        snapshot["errors"]["basic"] = str(e)
        try:  # fallback：至少拿到股票名称（新浪）
            snapshot["basic"] = {"股票简称": _fetch_name_sina(symbol)}
        except Exception as e2:  # noqa: BLE001
            snapshot["errors"]["basic_sina"] = str(e2)

    try:  # 估值指标：PE(TTM)/PB/总市值（东财估值历史，取最近一条）
        val = ak.stock_value_em(symbol=symbol)
        if val is not None and not val.empty:
            last = val.iloc[-1]
            snapshot["valuation"] = {
                "date": _norm_date(last["数据日期"]),
                "pe_ttm": float(last["PE(TTM)"]) if pd.notna(last.get("PE(TTM)")) else None,
                "pb": float(last["市净率"]) if pd.notna(last.get("市净率")) else None,
                "total_mv": float(last["总市值"]) / 1e8 if pd.notna(last.get("总市值")) else None,  # 亿元
                "ps_ttm": float(last["市销率"]) if pd.notna(last.get("市销率")) else None,
            }
    except Exception as e:  # noqa: BLE001
        snapshot["errors"]["valuation"] = str(e)

    try:  # 财务分析指标：ROE/毛利率/营收与利润增速（取最近4期）
        start_year = str(date.today().year - 2)
        fin = ak.stock_financial_analysis_indicator(symbol=symbol, start_year=start_year)
        if fin is not None and not fin.empty:
            cols = {
                "日期": "date",
                "净资产收益率(%)": "roe",
                "销售毛利率(%)": "gross_margin",
                "主营业务收入增长率(%)": "revenue_growth",
                "净利润增长率(%)": "profit_growth",
                "资产负债率(%)": "debt_ratio",
                "加权每股收益(元)": "eps",
            }
            keep = [c for c in cols if c in fin.columns]
            recent = fin[keep].rename(columns=cols).tail(4)
            recent["date"] = recent["date"].map(_norm_date)
            # NaN 不是合法 JSON，必须转 None，否则 API 序列化报错
            recent = recent.astype(object).where(pd.notna(recent), None)
            snapshot["financials"] = recent.to_dict(orient="records")
    except Exception as e:  # noqa: BLE001
        snapshot["errors"]["financials"] = str(e)

    if not any(k in snapshot for k in ("basic", "valuation", "financials")):
        raise DataFetchError(f"财务快照全部接口失败 {symbol}: {snapshot['errors']}")

    with tx() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO financial_snapshot VALUES(?,?,?)",
            (symbol, _now(), to_json(snapshot)),
        )
        _touch_cache(conn, key)
    return snapshot


def get_stock_name(symbol: str) -> str:
    row = query_one("SELECT payload FROM financial_snapshot WHERE symbol=?", (symbol,))
    if row:
        import json

        basic = json.loads(row["payload"]).get("basic", {})
        for k in ("股票简称", "证券简称"):
            if basic.get(k):
                return str(basic[k])
    return symbol
