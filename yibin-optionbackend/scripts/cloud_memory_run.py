#!/usr/bin/env python3
"""Seed minimal fixtures, run pipeline with --memory-log, emit MEMORY_REPORT_CLOUD.md."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = ROOT / ".test_data"
DATE = "2026-05-01"
LEAF = "gc_options"
N_INSTRUMENTS = 800
N_MINUTES = 120
N_ACTIVE = 400


def seed_fixtures() -> None:
    decoded_daily = TEST_ROOT / "decoded" / "daily" / LEAF
    cleaned = TEST_ROOT / "cleaned" / LEAF
    (decoded_daily / "definition").mkdir(parents=True, exist_ok=True)
    (cleaned / "ohlcv-1m").mkdir(parents=True, exist_ok=True)
    (cleaned / "tbbo_1m").mkdir(parents=True, exist_ok=True)

    definition = pd.DataFrame(
        {
            "instrument_id": range(1, N_INSTRUMENTS + 1),
            "raw_symbol": [f"OG{i:04d}" for i in range(1, N_INSTRUMENTS + 1)],
            "symbol": [f"OG{i:04d}" for i in range(1, N_INSTRUMENTS + 1)],
            "underlying": ["GC"] * N_INSTRUMENTS,
            "instrument_class": ["C"] * N_INSTRUMENTS,
            "asset": ["GC"] * N_INSTRUMENTS,
            "strike_price": [2000.0 + i for i in range(N_INSTRUMENTS)],
        }
    )
    definition.to_parquet(decoded_daily / "definition" / f"{DATE}.parquet", index=False)

    base_dt = pd.Timestamp(f"{DATE} 14:00:00", tz="UTC")
    minutes = pd.date_range(base_dt, periods=N_MINUTES, freq="1min")
    rows = []
    for iid in range(1, min(N_ACTIVE, N_INSTRUMENTS) + 1):
        for dt in minutes:
            rows.append(
                {
                    "instrument_id": iid,
                    "ts_event": dt,
                    "open": 2000.0,
                    "high": 2001.0,
                    "low": 1999.0,
                    "close": 2000.5,
                    "volume": 10,
                }
            )
    pd.DataFrame(rows).to_parquet(cleaned / "ohlcv-1m" / f"{DATE}.parquet", index=False)

    tbbo_rows = []
    for iid in range(1, min(N_ACTIVE, N_INSTRUMENTS) + 1):
        for dt in minutes:
            tbbo_rows.append(
                {
                    "instrument_id": iid,
                    "ts_minute": dt,
                    "bid_px_open": 1999.5,
                    "ask_px_open": 2000.5,
                    "mid_px_open": 2000.0,
                    "mid_px_close": 2000.0,
                }
            )
    pd.DataFrame(tbbo_rows).to_parquet(cleaned / "tbbo_1m" / f"{DATE}.parquet", index=False)


def _pipeline_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "OPTION_SOURCE_ROOT": str(TEST_ROOT / "source"),
            "OPTION_RAW_ROOT": str(TEST_ROOT / "raw"),
            "OPTION_DECODED_ROOT": str(TEST_ROOT / "decoded"),
            "OPTION_CLEANED_ROOT": str(TEST_ROOT / "cleaned"),
            "OPTION_MERGED_ROOT": str(TEST_ROOT / "merged"),
            "OPTION_MEMORY_LOG_DIR": str(TEST_ROOT / "logs" / "memory"),
            "ALIGN_INSTRUMENT_CHUNK": "200",
        }
    )
    return env


def run_pipeline() -> tuple[str, list[str]]:
    """Run Stage 2 then Stage 3 (CLI keeps only the last --stage if combined)."""
    env = _pipeline_env()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    logs: list[str] = []
    base = [
        sys.executable,
        "-m",
        "OptionBackend.run_pipeline",
        "--instrument",
        "gc",
        "--target-dates",
        DATE,
        "--memory-log",
        "--log-level",
        "INFO",
    ]
    for stage in ("2", "3"):
        proc = subprocess.run(
            [*base, "--stage", stage],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        logs.append(proc.stdout)
        if proc.returncode != 0:
            print(proc.stdout, file=sys.stderr)
            print(proc.stderr, file=sys.stderr)
            raise SystemExit(proc.returncode)
    return run_id, logs


def load_jsonl(log_dir: Path) -> list[dict]:
    paths = sorted(log_dir.glob("memory_*.jsonl"))
    if not paths:
        return []
    latest = paths[-1]
    records: list[dict] = []
    for line in latest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            records.append(json.loads(line))
    return records


def write_report(run_id: str, records: list[dict], stdout_logs: list[str]) -> Path:
    peak_global = max((r["rss_mb"] for r in records), default=0.0)
    stage_peaks: dict[str, float] = {}
    for r in records:
        stage_peaks[r["stage"]] = max(stage_peaks.get(r["stage"], 0.0), r["rss_mb"])
    top = sorted(records, key=lambda x: x["rss_delta_mb"], reverse=True)[:12]

    out = ROOT / "docs" / "MEMORY_REPORT_CLOUD.md"
    lines = [
        "# Cursor Cloud 内存管理运行报告",
        "",
        f"- **生成时间（UTC）**: {datetime.now(timezone.utc).isoformat()}",
        f"- **运行环境**: Cursor Cloud Agent",
        f"- **标的**: `gc`",
        f"- **测试数据**: 合成 fixture（`{LEAF}`，`{DATE}`，{N_ACTIVE} instruments × {N_MINUTES} 分钟）",
        f"- **run_id**: `{run_id}`",
        f"- **JSONL**: `.test_data/logs/memory/memory_{run_id}.jsonl`（若与 run 同时刻生成）",
        "",
        "## 运行命令",
        "",
        "```bash",
        "cd yibin-optionbackend",
        "python3 scripts/cloud_memory_run.py",
        "```",
        "",
        "## 全局峰值（RSS）",
        "",
        "| 指标 | 值 (MB) | 预算 (MB) | 状态 |",
        "|------|---------|-----------|------|",
    ]
    budgets = {"Stage1": 512, "Stage2": 2048, "Stage3": 512}
    lines.append(f"| **Global Peak** | **{peak_global:.1f}** | — | — |")
    for stage, peak in sorted(stage_peaks.items()):
        budget = budgets.get(stage, 0)
        ok = "OK" if peak <= budget else "超预算"
        lines.append(f"| {stage} Peak | {peak:.1f} | {budget} | {ok} |")

    lines.extend(
        [
            "",
            "## 分阶段增量 Top（rss_delta_mb）",
            "",
            "| # | Stage.Phase | Context | RSS (MB) | Delta (MB) |",
            "|---|-------------|---------|----------|------------|",
        ]
    )
    for i, r in enumerate(top, 1):
        lines.append(
            f"| {i} | {r['stage']}.{r['phase']} | {r['context']} | "
            f"{r['rss_mb']:.1f} | {r['rss_delta_mb']:+.1f} |"
        )

    lines.extend(
        [
            "",
            "## 控制台摘要（Stage 2 + 3）",
            "",
            "```text",
        ]
    )
    for block in stdout_logs:
        for line in block.splitlines():
            if "内存 [" in line or "Memory Report" in line or "Global RSS" in line or "Stage" in line and "Peak" in line:
                lines.append(line)
    lines.append("```")

    lines.extend(
        [
            "",
            "## JSONL 原始采样",
            "",
            "```jsonl",
        ]
    )
    for r in records:
        lines.append(json.dumps(r, ensure_ascii=False))
    lines.append("```")
    lines.append("")
    lines.append(
        "> Cloud 无生产 `/srv/quant` 数据；本报告为合成数据下的 RSS 参考。"
        "生产环境请对真实日期范围执行相同命令并对比 `global_peak_rss_mb`。"
    )

    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    seed_fixtures()
    run_id, logs = run_pipeline()
    log_dir = TEST_ROOT / "logs" / "memory"
    records = load_jsonl(log_dir)
    report = write_report(run_id, records, logs)
    print(f"Report written: {report}")
    print(f"JSONL latest: {sorted(log_dir.glob('memory_*.jsonl'))[-1] if list(log_dir.glob('memory_*.jsonl')) else 'none'}")


if __name__ == "__main__":
    main()
