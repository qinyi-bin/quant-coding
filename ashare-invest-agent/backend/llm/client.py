"""OpenAI 兼容 LLM 统一客户端。

- 任意 OpenAI 兼容服务（OpenAI/DeepSeek/Qwen/GLM/Ollama）共用一套配置；
- 429/5xx/网络错误指数退避重试，其余 4xx 立即抛 LLMError 并带上服务端 message（铁律17：422 先看 error.message）；
- 支持要求 JSON 输出并做解析校验；
- 无密钥或 LLM_MOCK=1 时进入 mock 模式：由调用方提供 mock_response，输出内容明确标注为模拟，
  绝不把模拟内容伪装成真实 LLM 分析（铁律12：禁编造）。
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

import config

logger = logging.getLogger(__name__)

MOCK_TAG = "【MOCK模拟输出，非真实LLM分析】"


class LLMError(RuntimeError):
    pass


def llm_available() -> bool:
    return not config.LLM_MOCK


def _extract_json(text: str) -> Any:
    """从回复中提取 JSON（兼容 ```json 围栏与前后缀杂质）。"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 退而求其次：截取首个 { 到末个 } 之间
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def chat(
    messages: list[dict[str, str]],
    *,
    expect_json: bool = False,
    temperature: float = 0.4,
    max_tokens: int = 4000,
    mock_response: Any = None,
    max_retries: int = 3,
) -> Any:
    """同步调用 chat completion。expect_json=True 时返回解析后的对象，否则返回字符串。"""
    if config.LLM_MOCK:
        if mock_response is None:
            raise LLMError("LLM 处于 mock 模式但调用方未提供 mock_response；请配置 LLM_API_KEY")
        logger.info("LLM mock 模式返回模拟内容")
        return mock_response

    url = f"{config.LLM_BASE_URL}/chat/completions"
    body = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if expect_json:
        body["response_format"] = {"type": "json_object"}

    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"}
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = httpx.post(url, json=body, headers=headers, timeout=180)
            if resp.status_code == 200:
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                if expect_json:
                    try:
                        return _extract_json(content)
                    except json.JSONDecodeError as e:
                        # JSON 解析失败也算可重试错误（模型偶发输出不合规）
                        last_err = LLMError(f"LLM 返回非合法 JSON: {e}; 原文片段: {content[:200]}")
                        logger.warning("%s (attempt %d)", last_err, attempt)
                        continue
                return content
            if resp.status_code in (429,) or resp.status_code >= 500:
                last_err = LLMError(f"HTTP {resp.status_code}: {resp.text[:300]}")
                logger.warning("LLM 可重试错误 %s (attempt %d)", last_err, attempt)
            else:
                # 其余 4xx：配置/请求错误，重试无意义，带服务端 message 直接上抛
                raise LLMError(f"LLM 请求被拒 HTTP {resp.status_code}: {resp.text[:500]}")
        except (httpx.TransportError, httpx.TimeoutException) as e:
            last_err = LLMError(f"网络错误: {e}")
            logger.warning("LLM 网络错误 (attempt %d): %s", attempt, e)
        if attempt < max_retries:
            time.sleep(2 ** attempt * 2)
    raise LLMError(f"LLM 调用失败（重试{max_retries}次后放弃）: {last_err}")
