#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v uv >/dev/null 2>&1; then
  echo "请先安装 uv，重开终端后再运行。详见 docs/getting-started.md" >&2
  exit 1
fi
exec uv run --locked python scripts/start.py
