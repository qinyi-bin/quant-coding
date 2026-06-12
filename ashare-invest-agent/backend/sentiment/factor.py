"""新闻情绪因子流水线：采集 → LLM 批量打分(-100~+100) → 日频因子入库。

无未来函数约束（铁律14）：
- 因子按"新闻发布自然日"落库；
- 回测/决策侧通过 get_factor_series(..., shift_for_trading=True) 读取时，
  T 日交易信号只使用 T-1 日及之前发布的新闻情绪（merge_asof 向前对齐）。
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict

import pandas as pd

import config
from data import akshare_adapter as da
from db import tx, query
from llm import client as llm

logger = logging.getLogger(__name__)

BATCH_SIZE = 15


def _score_batch(symbol: str, name: str, items: list[dict]) -> list[dict]:
    """对一批新闻打分，返回 [{idx, score, reason}]。"""
    numbered = "\n".join(
        f"{i}. [{n['publish_time']}] {n['title']}：{(n['content'] or '')[:150]}"
        for i, n in enumerate(items)
    )
    mock = {"scores": [{"idx": i, "score": 0, "reason": llm.MOCK_TAG} for i in range(len(items))]}
    result = llm.chat(
        [
            {"role": "system",
             "content": "你是A股新闻情绪分析师。对每条新闻判断其对该股票短期(1-5个交易日)股价的"
                        "影响倾向，打分范围-100(重大利空)到+100(重大利好)，0为中性/无关。"
                        "只基于新闻内容判断，不要臆测。输出JSON。"},
            {"role": "user",
             "content": f"股票: {name}({symbol})\n新闻列表:\n{numbered}\n\n"
                        '输出 JSON: {"scores": [{"idx": 序号, "score": 整数, "reason": "15字内理由"}]}，'
                        "scores 数组长度必须等于新闻条数。"},
        ],
        expect_json=True,
        temperature=0.1,
        mock_response=mock,
    )
    scores = result.get("scores", [])
    if len(scores) != len(items):
        logger.warning("打分条数不匹配: 期望%d 实际%d（缺失按中性0处理）", len(items), len(scores))
    by_idx = {int(s["idx"]): s for s in scores if isinstance(s.get("idx"), (int, float, str))}
    out = []
    for i in range(len(items)):
        s = by_idx.get(i, {"score": 0, "reason": "打分缺失,按中性"})
        score = max(-100, min(100, float(s.get("score", 0))))
        out.append({"idx": i, "score": score, "reason": str(s.get("reason", ""))[:50]})
    return out


def build_sentiment_factor(symbol: str, force: bool = False) -> dict:
    """对该股全部缓存新闻打分并聚合为日频因子。已打分日期默认跳过（除非 force）。"""
    news = da.get_news(symbol)
    name = da.get_stock_name(symbol)
    if not news:
        raise RuntimeError(f"无新闻数据: {symbol}")

    done_dates = set() if force else {
        r["date"] for r in query("SELECT date FROM sentiment_daily WHERE symbol=?", (symbol,))
    }
    pending = [n for n in news if n["publish_time"][:10] not in done_dates and n["publish_time"][:10]]
    scored: list[tuple[dict, dict]] = []
    for i in range(0, len(pending), BATCH_SIZE):
        batch = pending[i:i + BATCH_SIZE]
        for item, s in zip(batch, _score_batch(symbol, name, batch)):
            scored.append((item, s))

    by_day: dict[str, list] = defaultdict(list)
    for item, s in scored:
        day = item["publish_time"][:10]
        by_day[day].append({"title": item["title"][:60], "score": s["score"], "reason": s["reason"]})

    model = "mock" if config.LLM_MOCK else config.LLM_MODEL
    with tx() as conn:
        for day, details in by_day.items():
            avg = sum(d["score"] for d in details) / len(details)
            conn.execute(
                "INSERT OR REPLACE INTO sentiment_daily VALUES(?,?,?,?,?,?)",
                (symbol, day, round(avg, 2), len(details),
                 json.dumps(details, ensure_ascii=False), model),
            )
    n_days = len(query("SELECT date FROM sentiment_daily WHERE symbol=?", (symbol,)))
    return {"symbol": symbol, "new_scored_news": len(scored),
            "new_days": len(by_day), "total_days": n_days, "mock": config.LLM_MOCK}


def get_factor_series(symbol: str, start: str | None = None, end: str | None = None) -> list[dict]:
    sql = "SELECT date, score, n_news FROM sentiment_daily WHERE symbol=?"
    params: list = [symbol]
    if start:
        sql += " AND date>=?"
        params.append(start)
    if end:
        sql += " AND date<=?"
        params.append(end)
    return query(sql + " ORDER BY date", tuple(params))


def factor_for_backtest(symbol: str, trading_dates: list[str]) -> pd.Series:
    """对齐到交易日的因子序列：T 日取值 = T-1 日(含)之前最近一个自然日的情绪分。

    严格保证决策时刻 >= 特征可观测时刻（无未来函数）。无历史情绪的交易日为 NaN。
    """
    rows = get_factor_series(symbol)
    if not rows:
        return pd.Series(index=pd.to_datetime(trading_dates), dtype=float)
    f = pd.DataFrame(rows)
    f["date"] = pd.to_datetime(f["date"])
    f = f.sort_values("date")
    t = pd.DataFrame({"trade_date": pd.to_datetime(trading_dates)}).sort_values("trade_date")
    # 仅允许匹配严格早于交易日的情绪日期（T-1 及更早）
    merged = pd.merge_asof(
        t, f.rename(columns={"date": "senti_date"}),
        left_on="trade_date", right_on="senti_date",
        direction="backward", allow_exact_matches=False,
    )
    return pd.Series(merged["score"].values, index=merged["trade_date"].values, dtype=float)
