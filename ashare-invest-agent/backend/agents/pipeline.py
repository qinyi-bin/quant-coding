"""多角色研报流水线（顺序执行 + 一轮多空辩论，轻量实现，不依赖 LangGraph）。

流程：4 位分析师并列产出观点 → 多头/空头研究员各一轮辩论 → 研究经理汇总为结构化研报。
每个阶段通过 yield 上报进度，供 SSE 流式推送。
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterator

import config
from agents import context as ctx
from data import akshare_adapter as da
from db import tx, to_json
from llm import client as llm

SYSTEM_BASE = (
    "你是一家中国证券研究所的资深从业者，研究对象是A股上市公司。"
    "要求：只基于用户提供的真实数据进行分析，数据缺失处必须明确说明'数据不足'，严禁编造数字；"
    "用简体中文输出；观点要具体、可证伪，避免空话套话。"
    "本输出仅供研究学习，不构成投资建议。"
)

ANALYSTS = [
    ("fundamental", "基本面分析师",
     "从估值（PE/PB 与历史和行业比较）、盈利能力（ROE/毛利率）、成长性（营收/利润增速）、"
     "财务质量（负债率）四个维度给出基本面评估，并明确指出最关键的1-2个变量。",
     ctx.fundamental_context),
    ("technical", "技术面分析师",
     "从趋势（均线排列）、动量（近20/60日表现）、量能、波动率与关键支撑/压力位给出技术面评估。",
     ctx.technical_context),
    ("sentiment", "情绪分析师",
     "从新闻标题的密度、正负面倾向、市场关注度变化评估当前市场情绪，并指出可能的情绪拐点信号。",
     ctx.news_context),
    ("policy", "政策分析师",
     "从行业政策、监管动态评估政策环境对该公司的影响方向与强度；若政策信息有限必须如实说明。",
     ctx.policy_context),
]


def _mock(text: str) -> str:
    return f"{llm.MOCK_TAG}\n{text}"


def run_report_pipeline(symbol: str) -> Iterator[dict]:
    """逐阶段执行并 yield 进度事件，最终事件 type=done 携带研报。"""
    yield {"type": "stage", "stage": "data", "message": f"拉取 {symbol} 行情/财务/新闻数据..."}
    name = da.get_stock_name(symbol)
    try:
        da.get_financial_snapshot(symbol)
        name = da.get_stock_name(symbol)
    except Exception as e:  # noqa: BLE001
        yield {"type": "warn", "message": f"财务快照获取失败（继续，其余分析照常）: {e}"}

    analyst_outputs: dict[str, str] = {}
    for key, role, task, ctx_fn in ANALYSTS:
        yield {"type": "stage", "stage": key, "message": f"{role}分析中..."}
        try:
            data_ctx = ctx_fn(symbol)
        except Exception as e:  # noqa: BLE001
            analyst_outputs[key] = f"（{role}数据获取失败，本环节缺席：{e}）"
            yield {"type": "warn", "message": f"{role}数据获取失败: {e}"}
            continue
        out = llm.chat(
            [
                {"role": "system", "content": f"{SYSTEM_BASE} 你的角色:{role}。任务:{task}"},
                {"role": "user",
                 "content": f"股票: {name}({symbol})\n\n=== 数据 ===\n{data_ctx}\n\n"
                            f"请输出不超过400字的{role}观点，最后一行单独给出: 倾向=看多/中性/看空"},
            ],
            mock_response=_mock(f"{role}对{name}({symbol})的模拟观点：数据流水线联调用，无分析价值。\n倾向=中性"),
        )
        analyst_outputs[key] = out
        yield {"type": "analyst", "stage": key, "role": role, "content": out}

    all_views = "\n\n".join(
        f"【{role}】\n{analyst_outputs.get(key, '（缺席）')}" for key, role, _, _ in ANALYSTS
    )

    yield {"type": "stage", "stage": "bull", "message": "多头研究员陈述..."}
    bull = llm.chat(
        [
            {"role": "system", "content": f"{SYSTEM_BASE} 你的角色:多头研究员。"},
            {"role": "user",
             "content": f"以下是四位分析师对 {name}({symbol}) 的观点:\n{all_views}\n\n"
                        "请站在多头立场，提炼最有力的3条做多论据（必须引用上述数据），"
                        "并预判空头最可能的攻击点。不超过300字。"},
        ],
        mock_response=_mock("多头模拟论据。"),
    )
    yield {"type": "debate", "stage": "bull", "role": "多头研究员", "content": bull}

    yield {"type": "stage", "stage": "bear", "message": "空头研究员反驳..."}
    bear = llm.chat(
        [
            {"role": "system", "content": f"{SYSTEM_BASE} 你的角色:空头研究员。"},
            {"role": "user",
             "content": f"四位分析师观点:\n{all_views}\n\n多头研究员陈述:\n{bull}\n\n"
                        "请逐条反驳多头论据并给出最有力的3条做空/回避论据（必须引用数据）。不超过300字。"},
        ],
        mock_response=_mock("空头模拟论据。"),
    )
    yield {"type": "debate", "stage": "bear", "role": "空头研究员", "content": bear}

    yield {"type": "stage", "stage": "manager", "message": "研究经理汇总研报..."}
    latest_close = None
    try:
        start, end = ctx.default_range(90)
        latest_close = float(da.get_daily_bars(symbol, start, end)["close"].iloc[-1])
    except Exception:  # noqa: BLE001
        pass

    final = llm.chat(
        [
            {"role": "system",
             "content": f"{SYSTEM_BASE} 你的角色:研究经理，负责裁决辩论并输出最终结构化研报。"},
            {"role": "user",
             "content": (
                 f"股票: {name}({symbol})，最新收盘价: {latest_close}\n\n"
                 f"分析师观点:\n{all_views}\n\n多头:\n{bull}\n\n空头:\n{bear}\n\n"
                 "请输出 JSON（不要输出其它内容），字段：\n"
                 "rating: 评级，取值[买入,增持,中性,减持,卖出]；\n"
                 "target_low/target_high: 6-12个月目标价区间（数字，基于最新收盘价与估值推理，"
                 "若数据不足则为 null）；\n"
                 "confidence: 置信度0-1（数据缺失越多应越低）；\n"
                 "core_logic: 核心逻辑数组（3-5条字符串）；\n"
                 "risks: 风险提示数组（2-4条字符串）；\n"
                 "summary_md: 完整研报正文 markdown 字符串（含投资要点/基本面/技术面/情绪与政策/"
                 "辩论裁决/结论，800字以内）。"
             )},
        ],
        expect_json=True,
        mock_response={
            "rating": "中性", "target_low": None, "target_high": None, "confidence": 0.0,
            "core_logic": [f"{llm.MOCK_TAG} 流水线联调输出，无分析价值"],
            "risks": ["mock 输出不构成任何判断"],
            "summary_md": _mock(f"# {name}({symbol}) 研报（mock）\n流水线联调输出。"),
        },
    )

    payload = {
        "analysts": analyst_outputs, "bull": bull, "bear": bear, "final": final,
        "latest_close": latest_close,
    }
    with tx() as conn:
        cur = conn.execute(
            "INSERT INTO reports(symbol,name,created_at,rating,target_low,target_high,"
            "confidence,content_md,payload,llm_model) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (symbol, name, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
             final.get("rating"), final.get("target_low"), final.get("target_high"),
             final.get("confidence"), final.get("summary_md"), to_json(payload),
             "mock" if config.LLM_MOCK else config.LLM_MODEL),
        )
        report_id = cur.lastrowid

    yield {"type": "done", "report_id": report_id, "symbol": symbol, "name": name,
           "report": final, "mock": config.LLM_MOCK}
