#!/usr/bin/env bash
# 用法：./run-df.sh -m data_factory.reasoning_teacher --config configs/data_factory.json --input tests/df_fixtures/teacher.json --root /tmp/df-smoke --resume smoke-1 --live --limit 1
# 先加载 configs/.env（只填一次），再用 venv 跑，不用每次 export。
set -euo pipefail
cd "$(dirname "$0")"
set -a
source configs/.env
set +a
exec .venv-df/bin/python "$@"
