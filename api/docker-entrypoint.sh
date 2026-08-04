#!/bin/sh
# Boot for a managed host: normalise the database URL, migrate, then serve.
set -e

# Render, Heroku and Cloud SQL all hand out `postgres://` or `postgresql://`.
# SQLAlchemy 2.0 needs the driver named, and this project uses psycopg 3.
case "$DATABASE_URL" in
    postgresql+psycopg://*) ;;
    postgres://*)   DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgres://}" ;;
    postgresql://*) DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgresql://}" ;;
esac
export DATABASE_URL

# Only one service may migrate. Two racing `alembic upgrade head` runs on the
# same database is how a half-applied schema happens.
if [ "$RUN_MIGRATIONS" = "1" ]; then
    echo "running migrations..."
    alembic upgrade head
fi

exec uvicorn "${APP_MODULE:-app.main:app}" --host 0.0.0.0 --port "${PORT:-8000}"
