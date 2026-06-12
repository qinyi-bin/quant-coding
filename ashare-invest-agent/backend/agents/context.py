"""为各分析师准备数据上下文（全部来自 SQLite 缓存/AkShare，真实数据注入 prompt）。"""
from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd

from data import akshare_adapter as da
from db import query

POLICY_KEYWORDS = ("政策", "监管", "证监会", "央行", "财政", "发改委", "部委", "国务院",
                   "关税", "补贴", "税收", "立法", "规划", "试点", "整顿", "处罚")


def default_range(days: int = 365) -> tuple[str, str]:
    end = date.today()
    start = end - timedelta(days=days)
    return start.isoformat(), end.isoformat()


def fundamental_context(symbol: str) -> str:
    snap = da.get_financial_snapshot(symbol)
    parts = []
    basic = snap.get("basic", {})
    if basic:
        keep = {k: v for k, v in basic.items()
                if k in ("股票简称", "行业", "总市值", "流通市值", "上市时间")}
        parts.append("基本信息: " + json.dumps(keep, ensure_ascii=False, default=str))
    if snap.get("valuation"):
        parts.append("最新估值: " + json.dumps(snap["valuation"], ensure_ascii=False))
    if snap.get("financials"):
        parts.append("近4期财务指标(ROE/毛利率/营收增速/利润增速等): "
                     + json.dumps(snap["financials"], ensure_ascii=False))
    if snap.get("errors"):
        parts.append("注意-以下数据源获取失败(分析时勿编造对应数据): "
                     + json.dumps(snap["errors"], ensure_ascii=False))
    return "\n".join(parts)


def technical_context(symbol: str) -> str:
    start, end = default_range(365)
    df = da.get_daily_bars(symbol, start, end)
    close = df["close"].astype(float)
    out = {
        "最新收盘": round(float(close.iloc[-1]), 2),
        "近20日涨跌幅%": round(float(close.iloc[-1] / close.iloc[-21] - 1) * 100, 2) if len(close) > 21 else None,
        "近60日涨跌幅%": round(float(close.iloc[-1] / close.iloc[-61] - 1) * 100, 2) if len(close) > 61 else None,
        "MA5": round(float(close.tail(5).mean()), 2),
        "MA20": round(float(close.tail(20).mean()), 2),
        "MA60": round(float(close.tail(60).mean()), 2),
        "年化波动率%": round(float(close.pct_change().std() * (252 ** 0.5) * 100), 2),
        "区间最高": round(float(df["high"].astype(float).max()), 2),
        "区间最低": round(float(df["low"].astype(float).min()), 2),
    }
    vol = df["volume"].astype(float)
    out["量能近5日/近60日均值比"] = round(float(vol.tail(5).mean() / vol.tail(60).mean()), 2)
    tail = df.tail(10)[["date", "open", "high", "low", "close", "volume"]]
    return (f"近一年技术指标摘要: {json.dumps(out, ensure_ascii=False)}\n"
            f"最近10个交易日OHLCV:\n{tail.to_string(index=False)}")


def news_context(symbol: str, limit: int = 20) -> str:
    news = da.get_news(symbol)[:limit]
    lines = [f"- [{n['publish_time']}] {n['title']}（来源:{n['source']}）" for n in news]
    senti = query(
        "SELECT date, score, n_news FROM sentiment_daily WHERE symbol=? ORDER BY date DESC LIMIT 10",
        (symbol,),
    )
    txt = f"最近{len(lines)}条个股新闻标题:\n" + "\n".join(lines)
    if senti:
        txt += "\n\n已计算的日频情绪因子(近10日, -100~+100): " + json.dumps(senti, ensure_ascii=False)
    return txt


def policy_context(symbol: str, limit: int = 15) -> str:
    news = da.get_news(symbol)
    hits = [n for n in news if any(k in (n["title"] + (n["content"] or "")) for k in POLICY_KEYWORDS)]
    if not hits:
        return "近期个股新闻中未检索到明显政策/监管相关条目（分析时请明确说明政策信息有限，勿编造）。"
    lines = [f"- [{n['publish_time']}] {n['title']}: {(n['content'] or '')[:120]}" for n in hits[:limit]]
    return "政策/监管相关新闻摘录:\n" + "\n".join(lines)
