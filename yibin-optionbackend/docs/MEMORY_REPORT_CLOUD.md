# Cursor Cloud 内存管理运行报告

- **生成时间（UTC）**: 2026-05-23T10:44:58.236085+00:00
- **运行环境**: Cursor Cloud Agent
- **标的**: `gc`
- **测试数据**: 合成 fixture（`gc_options`，`2026-05-01`，400 instruments × 120 分钟）
- **run_id**: `20260523_104456`
- **JSONL**: `.test_data/logs/memory/memory_20260523_104456.jsonl`（若与 run 同时刻生成）

## 运行命令

```bash
cd yibin-optionbackend
python3 scripts/cloud_memory_run.py
```

## 全局峰值（RSS）

| 指标 | 值 (MB) | 预算 (MB) | 状态 |
|------|---------|-----------|------|
| **Global Peak** | **155.2** | — | — |
| Stage2 Peak | 155.2 | 2048 | OK |
| Stage3 Peak | 150.4 | 512 | OK |

## 分阶段增量 Top（rss_delta_mb）

| # | Stage.Phase | Context | RSS (MB) | Delta (MB) |
|---|-------------|---------|----------|------------|
| 1 | Stage3.merge_all | gc | 150.4 | +25.7 |
| 2 | Stage2.gold_filter | gc | 141.0 | +15.8 |
| 3 | Stage2.align_date | gc_options/2026-05-01 | 155.2 | +14.2 |
| 4 | Stage2.minute_align | gc | 155.2 | +14.2 |
| 5 | Stage3.definition_snapshot | gc_options/2026-05-01 | 138.9 | +13.8 |
| 6 | Stage3.merge_date | gc_options/2026-05-01 | 150.4 | +11.5 |
| 7 | Stage2.decode | gc | 125.2 | +0.5 |
| 8 | Stage2.tbbo_aggregate | gc | 141.0 | +0.0 |

## 控制台摘要（Stage 2 + 3）

```text
2026-05-23 10:44:57 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage2.decode] context=gc RSS=125.2MB delta=+0.5MB
2026-05-23 10:44:57 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage2.gold_filter] context=gc RSS=141.0MB delta=+15.8MB
2026-05-23 10:44:57 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage2.tbbo_aggregate] context=gc RSS=141.0MB delta=+0.0MB
2026-05-23 10:44:57 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage2.align_date] context=gc_options/2026-05-01 RSS=155.2MB delta=+14.2MB
2026-05-23 10:44:57 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage2.minute_align] context=gc RSS=155.2MB delta=+14.2MB
2026-05-23 10:44:57 [INFO] OptionBackend.pipeline.memory_monitor: === Memory Report [run_id=20260523_104457] ===
2026-05-23 10:44:57 [INFO] OptionBackend.pipeline.memory_monitor: Global RSS Peak: 155.2 MB
2026-05-23 10:44:58 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage3.definition_snapshot] context=gc_options/2026-05-01 RSS=138.9MB delta=+13.8MB
2026-05-23 10:44:58 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage3.merge_date] context=gc_options/2026-05-01 RSS=150.4MB delta=+11.5MB
2026-05-23 10:44:58 [INFO] OptionBackend.pipeline.memory_monitor: 内存 [Stage3.merge_all] context=gc RSS=150.4MB delta=+25.7MB
2026-05-23 10:44:58 [INFO] OptionBackend.pipeline.memory_monitor: === Memory Report [run_id=20260523_104457] ===
2026-05-23 10:44:58 [INFO] OptionBackend.pipeline.memory_monitor: Global RSS Peak: 150.4 MB
```

## JSONL 原始采样

```jsonl
{"stage": "Stage2", "phase": "decode", "context": "gc", "rss_mb": 125.15625, "rss_delta_mb": 0.47265625, "timestamp": "2026-05-23 10:44:57"}
{"stage": "Stage2", "phase": "gold_filter", "context": "gc", "rss_mb": 140.96484375, "rss_delta_mb": 15.8046875, "timestamp": "2026-05-23 10:44:57"}
{"stage": "Stage2", "phase": "tbbo_aggregate", "context": "gc", "rss_mb": 140.96484375, "rss_delta_mb": 0.0, "timestamp": "2026-05-23 10:44:57"}
{"stage": "Stage2", "phase": "align_date", "context": "gc_options/2026-05-01", "rss_mb": 155.203125, "rss_delta_mb": 14.23828125, "timestamp": "2026-05-23 10:44:57"}
{"stage": "Stage2", "phase": "minute_align", "context": "gc", "rss_mb": 155.203125, "rss_delta_mb": 14.23828125, "timestamp": "2026-05-23 10:44:57"}
{"stage": "Stage3", "phase": "definition_snapshot", "context": "gc_options/2026-05-01", "rss_mb": 138.90234375, "rss_delta_mb": 13.8046875, "timestamp": "2026-05-23 10:44:58"}
{"stage": "Stage3", "phase": "merge_date", "context": "gc_options/2026-05-01", "rss_mb": 150.35546875, "rss_delta_mb": 11.453125, "timestamp": "2026-05-23 10:44:58"}
{"stage": "Stage3", "phase": "merge_all", "context": "gc", "rss_mb": 150.35546875, "rss_delta_mb": 25.734375, "timestamp": "2026-05-23 10:44:58"}
```

> Cloud 无生产 `/srv/quant` 数据；本报告为合成数据下的 RSS 参考。生产环境请对真实日期范围执行相同命令并对比 `global_peak_rss_mb`。
