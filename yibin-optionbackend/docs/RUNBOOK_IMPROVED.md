# yibin-optionbackend 改进运行方案（v3）

在远程 **已有 DBN**、**桌面独立项目文件夹**、**Administrator 账户** 前提下，用 **tmux + 日志 + 分阶段** 稳定跑通 Stage 2/3。

---

## 改进点摘要

| 原做法 | 改进后 |
|--------|--------|
| SSH 直连长跑 | **tmux 会话**，断线不中断 |
| 无日志留存 | 每阶段 **`tee ~/gc-*.log`** |
| 一次跑完 2+3 | **先 Stage 2 验收再 Stage 3** |
| 环境变量易丢 | **`.env.sh` 一次配置，多次 source** |
| 代码易旧 | 上传后 **`check_remote_ready.sh` + tbbo 校验** |
| tmux 不会用 | 固定会话名 + **快捷键卡片**（见文末） |

---

## 一、本机：只上传桌面上的 `yibin-optionbackend`

**PowerShell（未 SSH），一行：**

```powershell
scp -i "C:\Users\Administrator\.ssh\options_server_key" -r "C:\Users\Administrator\Desktop\yibin-optionbackend" yibinqin@150.109.79.42:/srv/quant/research/options/
```

**不要上传**：`.venv`、`__pycache__`、`quant-data`、`*.dbn.zst`

**可选验证：**

```powershell
Test-Path "C:\Users\Administrator\Desktop\yibin-optionbackend\pyproject.toml"
```

---

## 二、服务器：一次性准备（约 5 分钟）

```bash
ssh yibinqin@150.109.79.42

export PROJ=/srv/quant/research/options/yibin-optionbackend
cd "$PROJ"

python3 -m venv .venv
source .venv/bin/activate
pip install -U pip && pip install -e .

bash scripts/check_remote_ready.sh
! grep -q "df.assign(side=df" OptionBackend/layer1/data_cleaning/tbbo_aggregate.py || { echo "修复 tbbo"; bash scripts/deploy_tbbo_aggregate_fix.sh; }
```

### 2.1 环境配置脚本（建议创建一次）

```bash
cat > "$PROJ/env.sh" << 'EOF'
export PROJ=/srv/quant/research/options/yibin-optionbackend
export OPTION_SOURCE_ROOT=/srv/quant/research/options/data/tmp/databento
export OPTION_RAW_ROOT=/srv/quant/shared_data/options/raw_data
export OPTION_DECODED_ROOT=/srv/quant/shared_data/options/decoded_data
export OPTION_CLEANED_ROOT=/srv/quant/shared_data/options/cleaned_data
export OPTION_MERGED_ROOT=/srv/quant/shared_data/options/merged
mkdir -p "$OPTION_RAW_ROOT" "$OPTION_DECODED_ROOT" "$OPTION_CLEANED_ROOT" "$OPTION_MERGED_ROOT"
EOF
```

以后每个 tmux 窗口先执行：

```bash
source /srv/quant/research/options/yibin-optionbackend/env.sh
source /srv/quant/research/options/yibin-optionbackend/.venv/bin/activate
cd "$PROJ"
```

### 2.2 确认只用已有数据

```bash
source env.sh
find "$OPTION_SOURCE_ROOT" -name "*.dbn.zst" | wc -l
# 有数量即可，本方案不下载新 DBN
```

---

## 三、tmux 会话规划（推荐）

| 会话名 | 用途 |
|--------|------|
| `gc-s2` | Stage 2 清洗（最久） |
| `gc-s3` | Stage 3 合并（较短，Stage 2 完成后再开） |
| `gc-mon` | 可选：只跑 `tail -f` 看日志 |

**不要**在未 detach 的情况下关 SSH 窗口；长跑务必 **`Ctrl+b` `d`**。

---

## 四、Stage 2（tmux 内执行）

```bash
tmux new -s gc-s2
source "$PROJ/env.sh"
source "$PROJ/.venv/bin/activate"
cd "$PROJ"

python -m OptionBackend.run_pipeline --dry-run --stage 2 --instrument gc

time python -m OptionBackend.run_pipeline --stage 2 --instrument gc --memory-log \
  2>&1 | tee ~/logs/gc-stage2-$(date +%Y%m%d_%H%M%S).log
```

**脱离 tmux（任务继续）：** `Ctrl+b` 然后 `d`

**稍后查看：**

```bash
tmux attach -t gc-s2
# 或
tail -f ~/logs/gc-stage2-*.log
```

**Stage 2 完成标志：**

```bash
source env.sh
ls "$OPTION_CLEANED_ROOT"/gc_futures/ohlcv_1m_aligned/ | head
ls "$OPTION_CLEANED_ROOT"/gc_options/ohlcv_1m_aligned/ | head
```

若 TBBO 曾失败：修好 `tbbo_aggregate.py` 后 **同一 session** 加 `--overwrite-tbbo` 重跑，不必重跑全部 decode。

---

## 五、Stage 3（新开 tmux，Stage 2 成功后）

```bash
tmux new -s gc-s3
source "$PROJ/env.sh"
source "$PROJ/.venv/bin/activate"
cd "$PROJ"

mkdir -p ~/logs
python -m OptionBackend.run_pipeline --stage 3 --instrument gc --memory-log \
  2>&1 | tee ~/logs/gc-stage3-$(date +%Y%m%d_%H%M%S).log
```

不传 `--target-dates` = 合并 **cleaned 里已有全部日期**。

仅合并部分日期时：

```bash
python -m OptionBackend.run_pipeline --stage 3 --instrument gc --memory-log \
  --target-dates 2026-05-07 2026-05-08 \
  2>&1 | tee ~/logs/gc-stage3-partial.log
```

---

## 六、验收

```bash
source env.sh
ls -lh "$OPTION_MERGED_ROOT"/gc_futures/ "$OPTION_MERGED_ROOT"/gc_options/
python3 -c "
import glob, os, pandas as pd
r=os.environ['OPTION_MERGED_ROOT']
for leaf in ('gc_futures','gc_options'):
    fs=sorted(glob.glob(f'{r}/{leaf}/*.parquet'))
    print(leaf, len(fs), 'files')
"
```

---

## 七、一键脚本（可选）

```bash
chmod +x scripts/run_tmux_pipeline.sh
./scripts/run_tmux_pipeline.sh s2    # 在 tmux gc-s2 里跑 Stage 2
./scripts/run_tmux_pipeline.sh s3    # 在 tmux gc-s3 里跑 Stage 3
./scripts/run_tmux_pipeline.sh attach-s2
```

见项目根目录 `scripts/run_tmux_pipeline.sh`。

---

## 八、tmux 速查卡

```text
Ctrl+b  d     脱离（断 SSH 也继续跑）  ← 最重要
Ctrl+b  [     翻历史输出，q 退出
Ctrl+b  c     新窗口
Ctrl+b  %     左右分屏

tmux ls                    列出会话
tmux attach -t gc-s2       回到 Stage 2
tmux kill-session -t gc-s2 结束会话（会停任务）
```

---

## 九、故障分支

| 现象 | 动作 |
|------|------|
| SSH 断了 | `tmux attach -t gc-s2` |
| `ts_minute` | 更新 `tbbo_aggregate.py`，`--overwrite-tbbo` |
| 无 `quality_checks` | 重新 scp 整个桌面文件夹 |
| Stage 3 无文件 | 先 `ls .../ohlcv_1m_aligned/` 确认 Stage 2 |
| 磁盘满 | `df -h /srv/quant/shared_data` |

---

## 十、明确不做

- 不下载新 Databento、不扩大日期
- 不从本机传 DBN
- 不在 SSH 里 `scp C:\...`

相关文档：[RUNBOOK_EXISTING_DATA_ONLY.md](RUNBOOK_EXISTING_DATA_ONLY.md) · [RUNBOOK_REMOTE.md](RUNBOOK_REMOTE.md)
