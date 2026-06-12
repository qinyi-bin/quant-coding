"""FastAPI 服务：K线/财务/新闻、研报 SSE、情绪因子、回测。"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
from agents.context import default_range
from agents.pipeline import run_report_pipeline
from backtest.engine import llm_suggest_strategy, run_backtest
from backtest.strategies import STRATEGY_REGISTRY
from data import akshare_adapter as da
from data.akshare_adapter import DataFetchError
from db import query, query_one
from sentiment.factor import build_sentiment_factor, get_factor_series

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="ashare-invest-agent", description="A股投研Agent（仅供研究学习，不构成投资建议）")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_mock": config.LLM_MOCK,
            "llm_model": "mock" if config.LLM_MOCK else config.LLM_MODEL}


# ---------------------------------------------------------------- 数据接口

@app.get("/api/stock/{symbol}/bars")
def get_bars(symbol: str, start: str | None = None, end: str | None = None):
    if not start or not end:
        d_start, d_end = default_range(365 * 3)
        start, end = start or d_start, end or d_end
    try:
        df = da.get_daily_bars(symbol, start, end)
    except DataFetchError as e:
        raise HTTPException(502, str(e)) from e
    return {"symbol": symbol, "name": da.get_stock_name(symbol),
            "bars": df.to_dict(orient="records")}


@app.get("/api/stock/{symbol}/financial")
def get_financial(symbol: str):
    try:
        return da.get_financial_snapshot(symbol)
    except DataFetchError as e:
        raise HTTPException(502, str(e)) from e


@app.get("/api/stock/{symbol}/news")
def get_news(symbol: str, limit: int = 50):
    try:
        return {"symbol": symbol, "news": da.get_news(symbol)[:limit]}
    except DataFetchError as e:
        raise HTTPException(502, str(e)) from e


# ---------------------------------------------------------------- 研报

@app.post("/api/report/{symbol}")
async def generate_report(symbol: str):
    """SSE 流式推送研报生成进度，最终事件 type=done 携带完整研报。"""

    async def event_stream():
        loop = asyncio.get_event_loop()
        queue: asyncio.Queue = asyncio.Queue()
        DONE = object()

        def producer():
            try:
                for event in run_report_pipeline(symbol):
                    loop.call_soon_threadsafe(queue.put_nowait, event)
            except Exception as e:  # noqa: BLE001 - 错误显式推给前端
                loop.call_soon_threadsafe(
                    queue.put_nowait, {"type": "error", "message": str(e)})
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, DONE)

        task = loop.run_in_executor(None, producer)
        while True:
            item = await queue.get()
            if item is DONE:
                break
            yield f"data: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"
        await task

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/reports")
def list_reports(symbol: str | None = None, limit: int = 20):
    sql = ("SELECT id,symbol,name,created_at,rating,target_low,target_high,confidence,llm_model "
           "FROM reports")
    params: tuple = ()
    if symbol:
        sql += " WHERE symbol=?"
        params = (symbol,)
    return query(sql + " ORDER BY id DESC LIMIT ?", params + (limit,))


@app.get("/api/reports/{report_id}")
def get_report(report_id: int):
    row = query_one("SELECT * FROM reports WHERE id=?", (report_id,))
    if not row:
        raise HTTPException(404, f"研报不存在: {report_id}")
    row["payload"] = json.loads(row["payload"]) if row.get("payload") else None
    return row


# ---------------------------------------------------------------- 情绪因子

@app.post("/api/sentiment/build/{symbol}")
async def sentiment_build(symbol: str, force: bool = False):
    try:
        return await asyncio.get_event_loop().run_in_executor(
            None, lambda: build_sentiment_factor(symbol, force))
    except (DataFetchError, RuntimeError) as e:
        raise HTTPException(502, str(e)) from e


@app.get("/api/sentiment/{symbol}")
def sentiment_series(symbol: str, start: str | None = None, end: str | None = None):
    return {"symbol": symbol, "series": get_factor_series(symbol, start, end),
            "details": query(
                "SELECT date, details FROM sentiment_daily WHERE symbol=? ORDER BY date DESC LIMIT 10",
                (symbol,))}


# ---------------------------------------------------------------- 回测

class BacktestRequest(BaseModel):
    symbol: str
    strategy: str = "dual_ma"
    params: dict = Field(default_factory=dict)
    start: str | None = None
    end: str | None = None
    cash: float = 1_000_000.0


@app.get("/api/strategies")
def list_strategies():
    return {
        k: {"label": v["label"], "needs_sentiment": v["needs_sentiment"],
            "param_space": {p: {"min": lo, "max": hi, "type": typ.__name__}
                            for p, (lo, hi, typ) in v["param_space"].items()}}
        for k, v in STRATEGY_REGISTRY.items()
    }


@app.post("/api/backtest")
async def backtest(req: BacktestRequest):
    try:
        return await asyncio.get_event_loop().run_in_executor(
            None, lambda: run_backtest(req.symbol, req.strategy, req.params,
                                       req.start, req.end, req.cash))
    except (ValueError, DataFetchError) as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/backtests")
def list_backtests(limit: int = 20):
    rows = query("SELECT id,created_at,symbol,strategy,params,start_date,end_date,metrics "
                 "FROM backtests ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["params"] = json.loads(r["params"]) if r["params"] else {}
        r["metrics"] = json.loads(r["metrics"]) if r["metrics"] else {}
    return rows


@app.get("/api/backtests/{bt_id}")
def get_backtest(bt_id: int):
    row = query_one("SELECT * FROM backtests WHERE id=?", (bt_id,))
    if not row:
        raise HTTPException(404, f"回测不存在: {bt_id}")
    for k in ("params", "metrics", "equity"):
        row[k] = json.loads(row[k]) if row.get(k) else None
    return row


@app.post("/api/strategy/suggest/{symbol}")
async def strategy_suggest(symbol: str):
    try:
        return await asyncio.get_event_loop().run_in_executor(
            None, lambda: llm_suggest_strategy(symbol))
    except (ValueError, DataFetchError) as e:
        raise HTTPException(400, str(e)) from e


# ---------------------------------------------------------------- 前端静态文件（生产模式）

_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=config.API_HOST, port=config.API_PORT)
