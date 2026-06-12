# -*- coding: utf-8 -*-
"""公共工具：路径、数据加载、matplotlib 中文配置。"""
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
FIG_DIR = OUTPUT_DIR / "figures"
REPORT_DIR = OUTPUT_DIR / "reports"

for d in (OUTPUT_DIR, FIG_DIR, REPORT_DIR):
    d.mkdir(parents=True, exist_ok=True)

DIM_ORDER = ["ALG", "DATA", "ETH", "IP", "GEO", "FIN"]
DIM_NAMES = {
    "ALG": "算法与技术安全",
    "DATA": "数据合规与安全",
    "ETH": "科技伦理",
    "IP": "知识产权",
    "GEO": "地缘政治与供应链",
    "FIN": "融资与商业化",
}
DIM_COLORS = {
    "ALG": "#E64B35", "DATA": "#4DBBD5", "ETH": "#00A087",
    "IP": "#3C5488", "GEO": "#F39B7F", "FIN": "#8491B4",
}
LIFECYCLE_ORDER = ["初创期", "成长期", "成熟期", "出海拓展期"]


def load_taxonomy():
    with open(DATA_DIR / "risk_taxonomy.json", encoding="utf-8") as f:
        return json.load(f)


def load_cases():
    with open(DATA_DIR / "risk_cases.json", encoding="utf-8") as f:
        return json.load(f)["cases"]


def setup_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["WenQuanYi Micro Hei", "Droid Sans Fallback"]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 150
    return plt
