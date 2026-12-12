#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "需要 Python 3.9+（python3 不在 PATH 里）" >&2
  exit 1
fi
python3 mediadock.py setup
