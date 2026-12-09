#!/usr/bin/env bash
# 本地/服务器一键启动（默认走方案 A 的 venv）
set -euo pipefail
cd "$(dirname "$0")"

PY="${PY:-/opt/ielts-coach/.venv/bin/python}"
PORT="${PORT:-8011}"
export ASR_MODEL="${ASR_MODEL:-small}"
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
export PYTHONUNBUFFERED=1

if [ ! -x "$PY" ]; then
  echo "找不到 $PY，改用系统 python（需已 pip install -r requirements.txt）" >&2
  PY="$(command -v python3)"
fi

exec "$PY" -m uvicorn server.app:app --host 127.0.0.1 --port "$PORT" --workers 1
