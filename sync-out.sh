#!/bin/bash
# 打包工作目录给云端 GPT Work：不含 venv、.env、git、缓存。
# 用法：./sync-out.sh
# 输出 /tmp/df-gptwork-YYYYMMDD-HHMM.tgz，传给 GPT Work 即可。
set -e
cd "$(dirname "$0")"
OUT="/tmp/df-gptwork-$(date +%Y%m%d-%H%M).tgz"
tar --exclude=".venv-df" --exclude="__pycache__" --exclude="*.pyc" \
    --exclude="configs/.env" --exclude=".git" \
    -czf "$OUT" .
echo "packed: $OUT"
ls -l "$OUT"
tar -tzf "$OUT" | grep -E "\.env$|venv|\.git/" || echo "check: no .env, no venv, no .git"
