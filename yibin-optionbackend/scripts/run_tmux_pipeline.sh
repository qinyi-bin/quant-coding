#!/usr/bin/env bash
# Helper: run pipeline stages inside named tmux sessions (existing remote data only).
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$PROJ/env.sh"
LOG_DIR="${HOME}/logs"

usage() {
  cat <<EOF
Usage: $0 {prepare|s2|s3|attach-s2|attach-s3|ls|kill-s2|kill-s3}

  prepare   - write env.sh and mkdir logs (once)
  s2        - new tmux session gc-s2, run Stage 2 with log
  s3        - new tmux session gc-s3, run Stage 3 with log
  attach-*  - attach to existing session
  ls        - tmux list-sessions
EOF
}

write_env() {
  cat > "$ENV_FILE" <<EOF
export PROJ=$PROJ
export OPTION_SOURCE_ROOT=/srv/quant/research/options/data/tmp/databento
export OPTION_RAW_ROOT=/srv/quant/shared_data/options/raw_data
export OPTION_DECODED_ROOT=/srv/quant/shared_data/options/decoded_data
export OPTION_CLEANED_ROOT=/srv/quant/shared_data/options/cleaned_data
export OPTION_MERGED_ROOT=/srv/quant/shared_data/options/merged
mkdir -p "\$OPTION_RAW_ROOT" "\$OPTION_DECODED_ROOT" "\$OPTION_CLEANED_ROOT" "\$OPTION_MERGED_ROOT"
EOF
  echo "Wrote $ENV_FILE"
}

run_in_tmux() {
  local session="$1"
  local cmd="$2"
  if tmux has-session -t "$session" 2>/dev/null; then
    echo "Session $session already exists. Use: $0 attach-${session#gc-} or kill first."
    exit 1
  fi
  mkdir -p "$LOG_DIR"
  tmux new-session -d -s "$session" -c "$PROJ" "$cmd"
  echo "Started tmux session: $session"
  echo "Attach: tmux attach -t $session"
  echo "Detach: Ctrl+b then d"
}

cmd_prepare() {
  write_env
  mkdir -p "$LOG_DIR"
  bash "$PROJ/scripts/check_remote_ready.sh" || true
}

cmd_s2() {
  write_env
  local log="$LOG_DIR/gc-stage2-$(date +%Y%m%d_%H%M%S).log"
  local inner="source $ENV_FILE && source $PROJ/.venv/bin/activate && cd $PROJ && \
python -m OptionBackend.run_pipeline --stage 2 --instrument gc --memory-log 2>&1 | tee $log"
  run_in_tmux "gc-s2" "bash -lc $(printf %q "$inner")"
  echo "Log: $log"
}

cmd_s3() {
  write_env
  local log="$LOG_DIR/gc-stage3-$(date +%Y%m%d_%H%M%S).log"
  local extra="${*:-}"
  local inner="source $ENV_FILE && source $PROJ/.venv/bin/activate && cd $PROJ && \
python -m OptionBackend.run_pipeline --stage 3 --instrument gc --memory-log $extra 2>&1 | tee $log"
  run_in_tmux "gc-s3" "bash -lc $(printf %q "$inner")"
  echo "Log: $log"
}

case "${1:-}" in
  prepare) cmd_prepare ;;
  s2) cmd_s2 ;;
  s3) shift; cmd_s3 "$@" ;;
  attach-s2) tmux attach -t gc-s2 ;;
  attach-s3) tmux attach -t gc-s3 ;;
  ls) tmux ls ;;
  kill-s2) tmux kill-session -t gc-s2 ;;
  kill-s3) tmux kill-session -t gc-s3 ;;
  *) usage; exit 1 ;;
esac
