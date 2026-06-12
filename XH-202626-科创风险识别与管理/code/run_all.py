# -*- coding: utf-8 -*-
"""一键运行全部分析流水线：数据集 → NLP识别 → 知识图谱 → 量化评分 → 图表 → 驾驶舱。"""
import subprocess
import sys
from pathlib import Path

STEPS = [
    "build_dataset.py",
    "nlp_risk_identifier.py",
    "knowledge_graph.py",
    "risk_scoring.py",
    "make_figures.py",
    "dashboard.py",
]


def main():
    here = Path(__file__).resolve().parent
    for step in STEPS:
        print(f"\n{'=' * 60}\n>>> 运行 {step}\n{'=' * 60}")
        ret = subprocess.run([sys.executable, str(here / step)], cwd=here)
        if ret.returncode != 0:
            print(f"[run_all] {step} 运行失败 (exit={ret.returncode})")
            sys.exit(ret.returncode)
    print("\n[run_all] 全流程执行完成，结果见 output/ 目录。")


if __name__ == "__main__":
    main()
