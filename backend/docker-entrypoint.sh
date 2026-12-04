#!/bin/sh
set -e
mkdir -p "$(dirname "${DB_FILE:-/data/voterguard.db}")" "${STORAGE_DIR:-/data/storage}"
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers
