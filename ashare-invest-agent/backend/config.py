"""全局配置：从项目根目录 .env 加载，环境变量优先级更高。"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# override=False：已存在的 shell 环境变量优先（部署环境注入的密钥不被 .env 覆盖）
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _get(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


LLM_BASE_URL = _get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
LLM_MODEL = _get("LLM_MODEL", "gpt-4o-mini")
LLM_API_KEY = _get("LLM_API_KEY")
LLM_MOCK = _get("LLM_MOCK") == "1" or not LLM_API_KEY  # 无密钥时自动降级为 mock 并明确标注

API_HOST = _get("API_HOST", "0.0.0.0")
API_PORT = int(_get("API_PORT", "8000"))

DB_PATH = PROJECT_ROOT / _get("DB_PATH", "data/ashare.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
