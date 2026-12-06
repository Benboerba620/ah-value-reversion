#!/usr/bin/env bash
# 用项目自己的 Python 环境（.venv）运行。不带参数 = 打开看板。
# 例：./avr.sh run --limit 20   ./avr.sh check   ./avr.sh serve --demo
cd "$(dirname "$0")" || exit 1
PY=".venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "还没安装：先运行 bash install.sh"
  exit 1
fi
[ $# -eq 0 ] && set -- serve --open
exec "$PY" -m avr "$@"
