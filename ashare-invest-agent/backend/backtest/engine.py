"""backtrader 回测引擎：A股交易成本、绩效统计、对比沪深300，结果入库。"""
from __future__ import annotations

import math
from datetime import datetime

import backtrader as bt
import pandas as pd

import config
from backtest.strategies import STRATEGY_REGISTRY, SentiPandasData, validate_params
from data import akshare_adapter as da
from db import tx, to_json
from llm import client as llm
from sentiment.factor import factor_for_backtest

COMMISSION_RATE = 0.00025   # 佣金万2.5（双边）
STAMP_DUTY = 0.0005         # 印花税千0.5（仅卖出）
MIN_COMMISSION = 5.0        # 单笔最低佣金5元


class AShareCommission(bt.CommInfoBase):
    params = (("stocklike", True), ("commtype", bt.CommInfoBase.COMM_PERC))

    def _getcommission(self, size, price, pseudoexec):
        turnover = abs(size) * price
        comm = max(turnover * COMMISSION_RATE, MIN_COMMISSION)
        if size < 0:  # 卖出收印花税
            comm += turnover * STAMP_DUTY
        return comm


def _limit_pct(symbol: str) -> float:
    if symbol.startswith(("300", "301", "688", "689")):
        return 0.20  # 创业板/科创板
    if symbol.startswith(("4", "8")):
        return 0.30  # 北交所
    return 0.10


def _build_feed(symbol: str, start: str, end: str) -> tuple[SentiPandasData, pd.DataFrame]:
    bars = da.get_daily_bars(symbol, start, end)
    df = bars[["date", "open", "high", "low", "close", "volume"]].copy()
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = df[c].astype(float)
    df["datetime"] = pd.to_datetime(df["date"])
    df = df.set_index("datetime").sort_index()
    senti = factor_for_backtest(symbol, [d.strftime("%Y-%m-%d") for d in df.index])
    df["senti"] = senti.values
    feed = SentiPandasData(dataname=df, senti=df.columns.get_loc("senti"))
    return feed, df


def _metrics(equity: pd.Series, benchmark: pd.Series, trades: dict) -> dict:
    rets = equity.pct_change().dropna()
    n = len(equity)
    total_ret = float(equity.iloc[-1] / equity.iloc[0] - 1)
    ann = float((1 + total_ret) ** (252 / max(n, 1)) - 1)
    sharpe = float(rets.mean() / rets.std() * math.sqrt(252)) if len(rets) > 1 and rets.std() > 0 else 0.0
    roll_max = equity.cummax()
    mdd = float(((equity - roll_max) / roll_max).min())
    bench_ret = float(benchmark.iloc[-1] / benchmark.iloc[0] - 1) if len(benchmark) else None
    won = trades.get("won", {}).get("total", 0)
    total_trades = trades.get("total", {}).get("closed", 0)
    return {
        "total_return": round(total_ret, 4),
        "annual_return": round(ann, 4),
        "sharpe": round(sharpe, 3),
        "max_drawdown": round(mdd, 4),
        "n_trades": total_trades,
        "win_rate": round(won / total_trades, 3) if total_trades else None,
        "benchmark_return": round(bench_ret, 4) if bench_ret is not None else None,
        "excess_return": round(total_ret - bench_ret, 4) if bench_ret is not None else None,
    }


def run_backtest(
    symbol: str,
    strategy: str,
    params: dict | None = None,
    start: str | None = None,
    end: str | None = None,
    cash: float = 1_000_000.0,
) -> dict:
    from agents.context import default_range

    if not start or not end:
        d_start, d_end = default_range(365 * 3)
        start, end = start or d_start, end or d_end

    spec = STRATEGY_REGISTRY.get(strategy)
    if not spec:
        raise ValueError(f"未知策略: {strategy}，可选: {list(STRATEGY_REGISTRY)}")
    clean_params = validate_params(strategy, params or {})

    feed, df = _build_feed(symbol, start, end)
    if spec["needs_sentiment"] and df["senti"].notna().sum() == 0:
        raise ValueError(
            f"策略 {strategy} 需要情绪因子，但 {symbol} 在区间内无任何可观测情绪数据；"
            "请先运行情绪因子流水线（POST /api/sentiment/build）"
        )

    cerebro = bt.Cerebro(cheat_on_open=True)
    cerebro.adddata(feed)
    cerebro.addstrategy(spec["cls"], limit_pct=_limit_pct(symbol), **clean_params)
    cerebro.broker.setcash(cash)
    cerebro.broker.addcommissioninfo(AShareCommission())
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
    cerebro.addanalyzer(bt.analyzers.TimeReturn, _name="timereturn")

    strat = cerebro.run()[0]

    tr = strat.analyzers.timereturn.get_analysis()
    eq_idx = pd.to_datetime(list(tr.keys()))
    equity = (1 + pd.Series(list(tr.values()), index=eq_idx)).cumprod() * cash
    trades_analysis = strat.analyzers.trades.get_analysis()

    bench_df = da.get_index_bars(start, end)
    bench = pd.Series(
        bench_df["close"].astype(float).values, index=pd.to_datetime(bench_df["date"])
    ).reindex(eq_idx).ffill()
    bench_norm = bench / bench.iloc[0] * cash if len(bench.dropna()) else pd.Series(dtype=float)

    metrics = _metrics(equity, bench.dropna(), dict(trades_analysis))
    equity_records = [
        {
            "date": d.strftime("%Y-%m-%d"),
            "value": round(float(v), 2),
            "benchmark": round(float(bench_norm.get(d)), 2) if d in bench_norm.index and pd.notna(bench_norm.get(d)) else None,
        }
        for d, v in equity.items()
    ]

    with tx() as conn:
        cur = conn.execute(
            "INSERT INTO backtests(created_at,symbol,strategy,params,start_date,end_date,metrics,equity) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), symbol, strategy,
             to_json(clean_params), start, end, to_json(metrics), to_json(equity_records)),
        )
        bt_id = cur.lastrowid

    return {
        "id": bt_id, "symbol": symbol, "strategy": strategy, "label": spec["label"],
        "params": clean_params, "start": start, "end": end,
        "metrics": metrics, "equity": equity_records,
    }


def llm_suggest_strategy(symbol: str) -> dict:
    """LLM 从模板白名单中选择策略并生成参数（不执行 LLM 生成的任意代码）。"""
    from agents.context import technical_context

    catalog = {
        k: {"label": v["label"], "needs_sentiment": v["needs_sentiment"],
            "param_space": {p: f"{lo}~{hi}" for p, (lo, hi, _) in v["param_space"].items()}}
        for k, v in STRATEGY_REGISTRY.items()
    }
    tech = technical_context(symbol)
    result = llm.chat(
        [
            {"role": "system",
             "content": "你是量化策略顾问。只能从给定模板中选择一个策略并给出参数（参数必须在范围内），"
                        "输出JSON，不要解释额外内容。仅供研究学习。"},
            {"role": "user",
             "content": f"股票 {symbol} 技术面数据:\n{tech}\n\n可选策略模板:\n{to_json(catalog)}\n\n"
                        '输出 JSON: {"strategy": "模板名", "params": {...}, "reason": "50字内理由"}'},
        ],
        expect_json=True,
        mock_response={"strategy": "dual_ma", "params": {"fast": 10, "slow": 30},
                       "reason": llm.MOCK_TAG},
    )
    strategy = result.get("strategy", "dual_ma")
    params = validate_params(strategy, result.get("params", {}))
    return {"strategy": strategy, "params": params,
            "reason": result.get("reason", ""), "mock": config.LLM_MOCK}
