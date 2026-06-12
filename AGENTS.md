# quant-coding

## Cursor Cloud specific instructions

### What this repo is
Two sibling Python projects implementing the **same** COMEX options/futures
quantitative **data pipeline** (batch ETL — there are **no web servers, ports,
databases, or long-running services**):

- `yibin-optionbackend/` — packaged, memory-optimized version (`option-backend-engineered`). **Use this one** for development. Installable via `pyproject.toml` / `requirements.txt`; exposes CLI `option-pipeline` (= `python -m OptionBackend.run_pipeline`).
- `quant-server-option-main/` — the original source + notebooks. **No dependency manifest**; if you need to run its `layer2/iv_greeks` or `notebooks/`, install extra deps manually (`numba numpy boto3` on top of the base deps).

Pipeline stages (read/write Parquet only):
`Stage 1 raw_data_fetch` → `Stage 2 data_cleaning` → `Stage 3 data_clean_merge`.

### Environment
- Dependencies are installed into the **system Python** (`/usr/bin/python3`, currently 3.12) via `pip --break-system-packages` (the startup update script does this). There is **no venv**; just run `python3`.
- Dependencies are unpinned (`pandas>=2.0`, etc.); the current resolved set includes `pandas 3.0.x` and works.

### Running the pipeline (non-obvious gotchas)
- The default data roots are absolute `/srv/quant/...` paths that **do not exist** here. Always override the `OPTION_*_ROOT` env vars to writable dirs before running:
  `OPTION_SOURCE_ROOT OPTION_RAW_ROOT OPTION_DECODED_ROOT OPTION_CLEANED_ROOT OPTION_MERGED_ROOT`.
- **`--stage` is single-valued** (argparse `choices`, last value wins). `--stage 2 --stage 3` runs **only Stage 3**. Run stages as **separate commands**: first `--stage 2`, then `--stage 3` (or use `--stage all`, which also runs Stage 1 fetch).
- **Stage 1** (`raw_data_fetch`) needs `DATABENTO_API_KEY` and is a placeholder; for local end-to-end work run Stage 2 then Stage 3 only.
- **Stage 2 decode** reads vendor `.dbn.zst` files from `OPTION_RAW_ROOT`. With no vendor data, seed the **decoded daily Parquet** (the decode output) under `$OPTION_DECODED_ROOT/daily/{leaf}/{schema}/{date}.parquet` for schemas `definition`, `tbbo`, `ohlcv-1m`, then run Stage 2 (decode becomes a no-op and the real cleaning/merge logic runs). The seeded `tbbo` frame **must include a `ts_minute` column** (the aggregator reads it from `TBBO_READ_COLUMNS`).
- Run commands from inside `yibin-optionbackend/` (e.g. `python3 -m OptionBackend.run_pipeline ...`).

### Lint / test / build
- There is **no configured linter and no automated test suite** in the repo. Use `python3 -m compileall OptionBackend` (from `yibin-optionbackend/`) as a syntax sanity check.
- "Build" = `pip install -e yibin-optionbackend` (editable). No compilation step.
