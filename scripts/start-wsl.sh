#!/usr/bin/env bash
# Opportunity Radar — WSL / Linux one-click launcher.
# Syncs dependencies, builds the UI if needed, registers a systemd --user
# service (with a Windows desktop shortcut when available) and opens the
# dashboard. Safe to run repeatedly.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

if ! command -v uv >/dev/null 2>&1; then
  echo "请先安装 uv（https://docs.astral.sh/uv/getting-started/installation/），重新打开终端后再运行。" >&2
  exit 1
fi

uv sync --locked
uv run --locked python scripts/start.py --prepare-only

PORT="${RADAR_PORT:-8010}"
RADAR="$ROOT/.venv/bin/opp-radar"
if [ ! -x "$RADAR" ]; then
  RADAR="$(command -v opp-radar || true)"
fi
if [ -z "$RADAR" ]; then
  echo "未找到 opp-radar 命令，请检查 uv sync 的输出。" >&2
  exit 1
fi

if ! "$RADAR" service install --port "$PORT" --shortcut; then
  echo "未能注册系统服务，改用后台进程启动。"
fi

"$RADAR" open --port "$PORT" "$@"
