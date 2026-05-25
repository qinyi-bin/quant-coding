# 期权数据湖管理方案

> 版本: v1.0 | 日期: 2026-05-24
>
> 适用范围: `yibin-optionbackend` 流水线产出的 Parquet 数据湖（非传统 SQL 数据库）。
> 默认根路径: `/srv/quant/shared_data/options`（可通过 `OPTION_*` 环境变量覆盖）。

---

## 目录

- [1. 概述](#1-概述)
- [2. 目录与分层结构](#2-目录与分层结构)
- [3. 各层职责与数据契约](#3-各层职责与数据契约)
- [4. 主键、分区与查询模式](#4-主键分区与查询模式)
- [5. 当前设计的优点](#5-当前设计的优点)
- [6. 优化空间分析](#6-优化空间分析)
- [7. 优化实施路线图](#7-优化实施路线图)
- [8. 明确不改动项](#8-明确不改动项)
- [9. 运维检查清单](#9-运维检查清单)
- [10. 相关文档](#10-相关文档)

---

## 1. 概述

本项目的「数据库」指 **基于 Parquet 文件的分层数据湖**，由三阶段流水线写入：

```text
Stage 1  raw_data       →  Databento 原始 .dbn.zst（按 job 目录归档）
Stage 2  data_cleaning   →  decoded_data / cleaned_data
Stage 3  data_clean_merge → merged（研究用日级宽表）
```

路径配置见 `OptionBackend/pipeline/config.py` 中的 `PipelinePaths`：

| 环境变量 | 默认路径 |
|----------|----------|
| `OPTION_SOURCE_ROOT` | `/srv/quant/research/options/data/tmp/databento` |
| `OPTION_RAW_ROOT` | `/srv/quant/shared_data/options/raw_data` |
| `OPTION_DECODED_ROOT` | `/srv/quant/shared_data/options/decoded_data` |
| `OPTION_CLEANED_ROOT` | `/srv/quant/shared_data/options/cleaned_data` |
| `OPTION_MERGED_ROOT` | `/srv/quant/shared_data/options/merged` |

字段级说明（merged 列含义、对齐规则等）详见父仓库文档  
`quant-server-option-main/OptionBackend/layer2/DataStructure.md`（与本文互补）。

---

## 2. 目录与分层结构

```text
/srv/quant/shared_data/options/
├── raw_data/
│   ├── definition/
│   ├── ohlcv-1m/
│   ├── tbbo/
│   └── statistics/          # 仅归档，未进入下游 merged
│       └── glbx_mdp3/
│           ├── gc_futures/
│           │   ├── _checkpoints/
│           │   └── <job_id>/    # Databento 批量下载目录
│           └── gc_options/
│               └── <job_id>/
├── decoded_data/
│   ├── definition/          # 历史遗留；流水线以 daily/ 为准
│   └── daily/
│       ├── gc_futures/
│       │   ├── definition/
│       │   ├── ohlcv-1m/
│       │   └── tbbo/
│       └── gc_options/
│           ├── definition/
│           ├── ohlcv-1m/
│           └── tbbo/
├── cleaned_data/
│   ├── definition_merge_report/   # 辅助检查报告
│   ├── gc_futures/
│   │   ├── definition/
│   │   ├── ohlcv-1m/
│   │   ├── ohlcv_1m_aligned/    # Stage 3 默认读此目录
│   │   ├── tbbo_1m/
│   │   └── tbbo_1m_aligned/
│   └── gc_options/
│       └── （同上）
└── merged/
    ├── definitions/               # definition 长表 / 最新快照
    ├── gc_futures/
    │   └── {YYYY-MM-DD}.parquet
    └── gc_options/
        └── {YYYY-MM-DD}.parquet
```

**命名注意**: `ohlcv-1m` 使用连字符；`ohlcv_1m_aligned` 使用下划线。脚本与文档引用路径时需区分。

---

## 3. 各层职责与数据契约

| 层级 | 粒度 | 作用 | 下游是否依赖 |
|------|------|------|----------------|
| `raw_data` | job 目录 | 保留 Databento 原始下载与 checkpoint | Stage 2 同步源；分析一般不直接读 |
| `decoded_data/daily` | leaf / schema / 日 | 稳定日级解码层，摆脱 job_id | Stage 2 黄金筛选输入 |
| `cleaned_data` | leaf / 类型 / 日 | 筛选后 definition、OHLCV、TBBO 1m、分钟对齐 | Stage 3 读 `*_aligned` |
| `merged` | leaf / 日 | 行情 + definition 宽表，研究直接使用 | IV、因子、回测 notebook |

### 3.1 Stage 2 产出（cleaned_data）

| 目录 | 来源 | 说明 |
|------|------|------|
| `definition/` | `decoded/daily/.../definition` + 黄金筛选 | 当日黄金相关标的快照 |
| `ohlcv-1m/` | 解码 OHLCV + instrument 白名单 | 原生 1 分钟 K 线 |
| `tbbo_1m/` | 原始 tbbo 聚合到分钟 | 不保留 tick 级 tbbo 副本 |
| `ohlcv_1m_aligned/` | 对 `ohlcv-1m` 做分钟网格对齐 | merge 默认输入 |
| `tbbo_1m_aligned/` | 对 `tbbo_1m` 做分钟网格对齐 | merge 默认输入 |

对齐规则摘要：

- 以单日、单 `leaf` 内 `ohlcv-1m` 与 `tbbo_1m` 的分钟键并集为 `datetime` 网格。
- 价格类字段按 `instrument_id` 前向填充；成交量等流量字段缺失填 `0`。

### 3.2 Stage 3 产出（merged）

- 路径: `merged/gc_futures/{date}.parquet`、`merged/gc_options/{date}.parquet`
- 合并键: `instrument_id` + `datetime`（`ohlcv_1m_aligned` 与 `tbbo_1m_aligned` 做 outer join，再左连 definition 快照）
- 期权表额外包含 `fut_*` 列（底层期货 definition 补充）

辅助产物:

- `merged/definitions/{leaf}_definition_long.parquet` — 全历史 definition 长表
- `merged/definitions/{leaf}_definition_latest.parquet` — 截至某日最新非空快照

---

## 4. 主键、分区与查询模式

### 4.1 逻辑主键

| 数据集 | 建议唯一键 | 说明 |
|--------|------------|------|
| `*_aligned` | `(instrument_id, datetime)` | 同一 `file_date` 文件内应无重复 |
| `merged` | `(instrument_id, datetime, file_date)` | `file_date` 为输出交易日 |

验收示例:

```bash
source env.sh
python3 - <<'PY'
import glob, os, pandas as pd
r = os.environ["OPTION_MERGED_ROOT"]
for leaf in ("gc_futures", "gc_options"):
    for f in sorted(glob.glob(f"{r}/{leaf}/*.parquet"))[:3]:
        df = pd.read_parquet(f, columns=["instrument_id", "datetime"])
        dup = df.duplicated(["instrument_id", "datetime"]).sum()
        print(leaf, os.path.basename(f), "rows", len(df), "dup", dup)
PY
```

### 4.2 物理分区（当前）

- **一级分区**: `leaf_name`（`gc_futures` / `gc_options`）
- **二级分区**: 文件名 `{YYYY-MM-DD}.parquet`
- **无** Hive 式 `year=/month=` 目录（日文件即分区）

### 4.3 查询模式与表现

| 查询场景 | 当前结构 | 表现 |
|----------|----------|------|
| 单日全市场（回测某日、跑 merge） | 读 1 个日文件 | 优 |
| 流水线增量 / `--overwrite-tbbo` | 按日覆盖 | 优 |
| 单合约跨多日历史 | 扫描 N 个日文件 | 差 |
| 跨月全合约面板 | 大量小文件 open | 差 |
| 仅需 OHLC、不需 TBBO | merged 宽表列多 | 一般（需列裁剪） |

---

## 5. 当前设计的优点

以下设计 **建议保留**，不宜为「更正规」而整体推倒：

1. **`decoded_data/daily`** 脱离 `raw_data` 的 `job_id`，按品种 + schema + 日期组织，是稳定分析层。
2. **日文件 + leaf 目录** 与 Stage 2/3 增量、`--overwrite-*` 重跑策略一致（见 `data_merger.available_market_dates`）。
3. **`_aligned` 独立目录** 不覆盖原始清洗结果，便于回溯与局部重算。
4. **`merged` 宽表** 一次 `read_parquet` 即可研究，降低 notebook 拼接成本。
5. **`DTYPE_DOWNGRADE_MAP`**（`pipeline/memory_utils.py`）控制数值类型，有利于内存与体积。

---

## 6. 优化空间分析

### 6.1 存储冗余（磁盘，优先级最高）

同一条数据链路可能存多份：

```text
decoded/daily/.../ohlcv-1m + tbbo
    → cleaned/.../ohlcv-1m + tbbo_1m
    → cleaned/.../ohlcv_1m_aligned + tbbo_1m_aligned
    → merged/.../{date}.parquet（再次 denormalize definition）
```

| 冗余点 | 原因 | 建议 |
|--------|------|------|
| `ohlcv-1m` vs `ohlcv_1m_aligned` | 对齐扩展分钟网格，体积常更大 | 稳定后仅长期保留 `_aligned`；非 aligned 冷归档 |
| `tbbo_1m` vs `tbbo_1m_aligned` | 同上 | 同上；merge 已只读 `_aligned` |
| definition 多层复制 | decoded / cleaned / merged 均有 | merged 侧考虑星型拆分（见 6.4） |
| options 的 `fut_*` | 底层期货字段在每行期权分钟上重复 | 规模化后拆 `dim_underlying` |

### 6.2 文件格式与压缩（实现成本低）

当前各模块普遍使用:

```python
df.to_parquet(path, index=False)  # 未统一 compression / row_group
```

建议统一写入策略:

- `compression="zstd"`（或 CPU 紧张时用 `snappy`）
- 写前 `downgrade_dtypes`（与 `MEMORY_MANAGEMENT_PLAN.md` 一致）
- 对 `symbol`、`leaf_name` 等低基数字段使用 dictionary encoding（PyArrow 写表）

全历史 GC 期权对齐后，通常可获得可观的体积与 IO 改善。

### 6.3 二级分区与 Rollup（查询性能）

在 **不替换** 现有日文件的前提下，可增加衍生数据集:

```text
cleaned_data/rollup/
  month=2026-05/
    gc_futures_ohlcv_1m_aligned.parquet   # 按月、按 instrument_id 排序
    gc_options_tbbo_1m_aligned.parquet
```

或使用 **DuckDB / Polars** 对外注册多目录外表，避免改动物理日文件布局。

### 6.4 merged 宽表 vs 星型模型（规模化研究）

| 模型 | 优点 | 缺点 |
|------|------|------|
| 当前宽表 | notebook 友好、单文件完整 | definition / `fut_*` 重复占空间 |
| 星型（可选） | 事实表窄、维度表可复用 | 研究端需 join；流水线需多写一路 |

可选星型布局（与现有宽表 **并行产出**，不替换默认）:

```text
merged/
  facts/
    gc_options_market/{date}.parquet      # instrument_id, datetime, 行情列
  dims/
    instrument_def/{date}.parquet         # instrument_id, definition 列
    fut_underlying/{date}.parquet         # underlying_id → fut_*
```

### 6.5 元数据与命名规范

| 问题 | 影响 | 建议 |
|------|------|------|
| `ohlcv-1m` vs `ohlcv_1m_aligned` 命名不一致 | 路径易写错 | 新目录统一 snake_case；旧路径只读兼容 |
| 缺少数据集级 manifest | 难排查缺日、缺 schema | 每阶段写 `manifest.json`（日期、行数、校验和、源文件列表） |
| `decoded_data/definition/` 与 `daily/` 并存 | 新人困惑 | 文档与检查脚本以 `daily/` 为准 |

### 6.6 Definition 长表膨胀

`merged/definitions/*_definition_long.parquet` 随历史增长。已有 `IncrementalDefinitionSnapshots` 减轻全量重算，但文件仍会变大。

可选策略:

- 按年/月分片: `gc_options_definition_long_2026.parquet`
- 定期 compaction 任务（append + 合并小文件）

### 6.7 未入湖能力

- `raw_data/statistics/` 未进入 `cleaned` / `merged`：若策略需要，需单独 schema 与 Stage 2 扩展，非现有结构缺陷。

---

## 7. 优化实施路线图

| 优先级 | 动作 | 成本 | 收益 | 是否改流水线契约 |
|--------|------|------|------|------------------|
| **P0** | 统一 Parquet 写入: zstd + dtype downgrade | 低 | 磁盘、内存 | 否（列语义不变） |
| **P0** | 制定 **保留策略**: 长期仅保留 `*_aligned` + `merged`；其余 tier 归档 | 低 | 磁盘（全历史 GC 最明显） | 否 |
| **P1** | 增加 `manifest.json` / 按日质量摘要 | 中 | 运维、缺日排查 | 否（增量元数据） |
| **P1** | 扩展 `check_remote_ready.sh`：路径命名、关键目录存在性 | 低 | 少踩路径错误 | 否 |
| **P2** | 按月或按 `instrument_id` rollup 衍生集 | 中 | 单合约多日、跨日面板 | 否（并行数据集） |
| **P2** | merged 星型窄表（可选产物） | 中高 | 大规模期权研究 IO | 否（可选输出） |
| **P3** | DuckDB 外表 / 轻量 catalog | 中高 | 统一 SQL 查询多目录 | 否 |

**推荐顺序**: P0 存储策略与压缩 → P1 可观测性 → 按实际查询瓶颈再启 P2/P3。

---

## 8. 明确不改动项

以下约定与代码强绑定，**勿在未改代码前调整物理布局**:

- `cleaned_data/{leaf}/ohlcv_1m_aligned/`、`tbbo_1m_aligned/` 作为 Stage 3 默认输入（`data_merger.MARKET_SCHEMA_DIRS`）
- 合并主键 `instrument_id` + `datetime`
- `decoded_data/daily/{leaf}/{schema}/{date}.parquet` 日文件命名
- 将 merge 默认输出改为仅窄表（会破坏现有 notebook 与 `DataStructure.md` 约定）

---

## 9. 运维检查清单

### 9.1 环境变量

```bash
# 示例: $PROJ/env.sh
export OPTION_SOURCE_ROOT=/srv/quant/research/options/data/tmp/databento
export OPTION_RAW_ROOT=/srv/quant/shared_data/options/raw_data
export OPTION_DECODED_ROOT=/srv/quant/shared_data/options/decoded_data
export OPTION_CLEANED_ROOT=/srv/quant/shared_data/options/cleaned_data
export OPTION_MERGED_ROOT=/srv/quant/shared_data/options/merged
```

### 9.2 分层健康检查

```bash
cd /srv/quant/research/options/yibin-optionbackend
source env.sh 2>/dev/null || true
source .venv/bin/activate

# 源码与补丁
bash scripts/check_remote_ready.sh

# DBN 源（仅统计，本方案不强制下载）
find "$OPTION_SOURCE_ROOT" -name "*.dbn.zst" | wc -l

# Stage 2 关键产物
for leaf in gc_futures gc_options; do
  echo "== $leaf aligned =="
  ls "$OPTION_CLEANED_ROOT/$leaf/ohlcv_1m_aligned" 2>/dev/null | wc -l
  ls "$OPTION_CLEANED_ROOT/$leaf/tbbo_1m_aligned" 2>/dev/null | wc -l
done

# Stage 3 产物
ls -lh "$OPTION_MERGED_ROOT"/gc_futures/ "$OPTION_MERGED_ROOT"/gc_options/ 2>/dev/null | head

# 磁盘
df -h "$(dirname "$OPTION_MERGED_ROOT")"
```

### 9.3 局部重跑与数据层关系

| 场景 | 推荐参数 | 影响的 cleaned 目录 |
|------|----------|---------------------|
| 只修 TBBO 聚合 | `--overwrite-tbbo` | `tbbo_1m`、`tbbo_1m_aligned` |
| 只修分钟对齐 | `--overwrite-align` | `ohlcv_1m_aligned`、`tbbo_1m_aligned` |
| 重解码 | `--overwrite-decode` | `decoded/daily` 及下游全部 |
| 只合并部分日 | Stage 3 `--target-dates` | 仅 `merged/` |

---

## 10. 相关文档

| 文档 | 内容 |
|------|------|
| [`DataStructure.md`](../../quant-server-option-main/OptionBackend/layer2/DataStructure.md) | merged 字段说明、对齐填充规则（父仓库） |
| [`MEMORY_MANAGEMENT_PLAN.md`](MEMORY_MANAGEMENT_PLAN.md) | dtype、分块读、内存预算 |
| [`RUNBOOK_IMPROVED.md`](RUNBOOK_IMPROVED.md) | 远程 tmux 跑 Stage 2/3 |
| [`ENGINEERING_IMPROVEMENT_PLAN.md`](ENGINEERING_IMPROVEMENT_PLAN.md) | 代码工程化改造 |
| `OptionBackend/pipeline/config.py` | `PipelinePaths` 环境变量默认值 |

---

## 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| v1.0 | 2026-05-24 | 首版：数据湖分层、优化分析与实施路线图 |
