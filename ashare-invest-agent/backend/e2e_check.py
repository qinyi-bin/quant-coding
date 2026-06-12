"""端到端实跑验证脚本：数据 → 情绪因子 → 研报 → 回测，逐项打印真实输出摘要。

用法: python e2e_check.py [symbol]   （默认 600519 贵州茅台）
"""
from __future__ import annotations

import json
import sys

import config
from agents.context import default_range
from agents.pipeline import run_report_pipeline
from backtest.engine import run_backtest
from data import akshare_adapter as da
from db import query_one
from sentiment.factor import build_sentiment_factor, factor_for_backtest


def main(symbol: str) -> None:
    print(f"=== E2E 验证 {symbol} | LLM 模式: {'MOCK(无密钥)' if config.LLM_MOCK else config.LLM_MODEL} ===\n")

    # 1. 数据层
    start, end = default_range(365 * 3)
    bars = da.get_daily_bars(symbol, start, end)
    print(f"[1] 行情: {len(bars)} 根日K, {bars['date'].iloc[0]} ~ {bars['date'].iloc[-1]}, "
          f"最新收盘 {bars['close'].iloc[-1]}")
    snap = da.get_financial_snapshot(symbol)
    print(f"[1] 财务快照: 名称={da.get_stock_name(symbol)}, "
          f"估值={json.dumps(snap.get('valuation'), ensure_ascii=False)}, "
          f"财务期数={len(snap.get('financials', []))}, 失败子项={list(snap.get('errors', {}))}")
    news = da.get_news(symbol)
    print(f"[1] 新闻: {len(news)} 条, 最新: [{news[0]['publish_time']}] {news[0]['title'][:40]}")
    bench = da.get_index_bars(start, end)
    print(f"[1] 沪深300基准: {len(bench)} 根日K\n")

    # 2. 情绪因子
    info = build_sentiment_factor(symbol)
    print(f"[2] 情绪因子: 新打分 {info['new_scored_news']} 条新闻, 累计 {info['total_days']} 天")
    senti = factor_for_backtest(symbol, bars["date"].tolist())
    print(f"[2] 对齐交易日后非空因子天数: {int(senti.notna().sum())} (T-1 约束)\n")

    # 3. 研报流水线
    final_event = None
    for ev in run_report_pipeline(symbol):
        if ev["type"] in ("stage", "warn", "error"):
            print(f"[3] {ev.get('message', '')}")
        if ev["type"] == "done":
            final_event = ev
    assert final_event, "研报流水线未产出最终事件"
    rid = final_event["report_id"]
    row = query_one("SELECT id, rating, confidence, length(content_md) AS md_len, llm_model "
                    "FROM reports WHERE id=?", (rid,))
    print(f"[3] 研报已入库: {row}\n")

    # 4. 回测（双均线 + 情绪门控双均线）
    for strat, params in (("dual_ma", {"fast": 10, "slow": 30}),
                          ("sentiment_gate", {"fast": 10, "slow": 30,
                                              "senti_min": -50, "senti_exit": -80})):
        r = run_backtest(symbol, strat, params, start, end)
        print(f"[4] 回测 {strat}: id={r['id']} 指标={json.dumps(r['metrics'], ensure_ascii=False)} "
              f"净值点数={len(r['equity'])}")

    print("\n=== E2E 全部通过 ===")
    if config.LLM_MOCK:
        print("注意: LLM 为 MOCK 模式，研报/情绪打分为标注过的模拟内容；"
              "配置 LLM_API_KEY 后需重新实测真实打分质量。")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "600519")
