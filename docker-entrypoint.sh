#!/bin/sh
# Marubatsu Docker entrypoint — auto-run DB migrations before starting the app.
#
# On container start, apply any pending Alembic migrations (alembic upgrade head)
# BEFORE uvicorn starts, so a new deploy automatically brings the DB up to date.
#
# Rules (anh + Backend):
# - Only non-destructive migrations (add table/column, backfill data). No seed/reset.
# - If the migration fails, exit non-zero immediately (deploy fails) — NEVER start
#   the app on a half-migrated DB.
set -e

if [ -z "$DATABASE_URL" ]; then
  echo "[entrypoint] ERROR: DATABASE_URL is not set. Refusing to start." >&2
  exit 1
fi

echo "[entrypoint] Running database migrations (alembic upgrade head)..."
alembic upgrade head
echo "[entrypoint] Migrations complete."

echo "[entrypoint] Starting app: $*"
exec "$@"
