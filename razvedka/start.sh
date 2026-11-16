#!/usr/bin/env bash
# Запуск «Разведки»: ./start.sh  (порт по умолчанию 8000, можно переопределить PORT=8080 ./start.sh)
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"
PY="${PYTHON:-python3}"

if ! "$PY" -c "import requests, bs4, lxml" 2>/dev/null; then
  echo "Не хватает зависимостей. Установите их:" >&2
  echo "  $PY -m pip install -r requirements.txt" >&2
  exit 1
fi

echo "Разведка ФАЙЕРПРОМ · СЗФО — http://localhost:$PORT"
exec "$PY" server.py --port "$PORT"
