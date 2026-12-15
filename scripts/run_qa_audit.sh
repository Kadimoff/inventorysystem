#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
QA_DATABASE_NAME="${QA_DATABASE_NAME:-inventory_qa}"
QA_BACKEND_URL="${QA_BACKEND_URL:-http://127.0.0.1:7788}"
QA_PORTAL_URL="${QA_PORTAL_URL:-http://127.0.0.1:3100}"
ARTIFACT_DIR="$FRONTEND_DIR/qa-artifacts/runtime"

if [[ ! "$QA_DATABASE_NAME" =~ ^[A-Za-z0-9_]*qa[A-Za-z0-9_]*$ ]]; then
  echo "Refusing to reset a database whose name does not contain 'qa': $QA_DATABASE_NAME" >&2
  exit 2
fi

mkdir -p "$ARTIFACT_DIR"
backend_pid=""
frontend_pid=""
cleanup() {
  [[ -n "$frontend_pid" ]] && kill "$frontend_pid" 2>/dev/null || true
  [[ -n "$backend_pid" ]] && kill "$backend_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd "$BACKEND_DIR"
QA_DATABASE_NAME="$QA_DATABASE_NAME" .venv/bin/python manage.py shell -c \
  "import os, psycopg2; from psycopg2 import sql; from django.conf import settings; d=settings.DATABASES['default']; name=os.environ['QA_DATABASE_NAME']; c=psycopg2.connect(dbname='postgres', user=d['USER'], password=d['PASSWORD'], host=d['HOST'], port=d['PORT']); c.autocommit=True; q=c.cursor(); q.execute('SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()', (name,)); q.execute(sql.SQL('DROP DATABASE IF EXISTS {}').format(sql.Identifier(name))); q.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name))); q.close(); c.close()"

export DB_NAME="$QA_DATABASE_NAME"
# settings prefer DATABASE_URL over DB_NAME (also from .env files, via setdefault);
# an empty exported value blocks both, so migrate/seed can only reach the QA database
export DATABASE_URL=""
export DJANGO_SECRET_KEY="${DJANGO_SECRET_KEY:-qa-audit-secret-key-2026-at-least-32-bytes}"
export DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost"
export API_CORS_ALLOWED_ORIGINS="$QA_PORTAL_URL"
export FRONTEND_PUBLIC_URL="$QA_PORTAL_URL"
# The browser audit deliberately exercises every authenticated surface from one
# loopback address. Keep product throttling enabled, but give this isolated QA
# client enough headroom; the 429 boundary is covered by backend unit tests.
export API_RATE_LIMIT_PER_MINUTE="${QA_API_RATE_LIMIT_PER_MINUTE:-10000}"

effective_db="$(.venv/bin/python manage.py shell -c "from django.conf import settings; print(settings.DATABASES['default']['NAME'])" | tail -n 1)"
if [[ "$effective_db" != "$QA_DATABASE_NAME" ]]; then
  echo "Refusing to continue: Django resolves to database '$effective_db', expected '$QA_DATABASE_NAME'." >&2
  exit 1
fi

.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py seed_qa_audit
.venv/bin/python manage.py runserver 127.0.0.1:7788 --noreload >"$ARTIFACT_DIR/backend.log" 2>&1 &
backend_pid=$!

cd "$FRONTEND_DIR"
NEXT_PUBLIC_API_BASE_URL="$QA_BACKEND_URL/api/v2" npm run build
PORT=3100 HOSTNAME=127.0.0.1 NEXT_PUBLIC_API_BASE_URL="$QA_BACKEND_URL/api/v2" \
  npm start >"$ARTIFACT_DIR/frontend.log" 2>&1 &
frontend_pid=$!

for _ in $(seq 1 40); do
  if curl --fail --silent "$QA_BACKEND_URL/api/v2/health/" >/dev/null \
    && curl --fail --silent "$QA_PORTAL_URL/" >/dev/null; then
    break
  fi
  sleep 0.25
done
curl --fail --silent "$QA_BACKEND_URL/api/v2/health/" >/dev/null
curl --fail --silent "$QA_PORTAL_URL/" >/dev/null

set +e
QA_BACKEND_URL="$QA_BACKEND_URL" QA_PORTAL_URL="$QA_PORTAL_URL" npm run test:e2e
test_status=$?
set -e

smtp_status=0
if [[ "${QA_RUN_GMAIL:-0}" == "1" ]]; then
  recipient="${QA_GMAIL_RECIPIENT:-$EMAIL_HOST_USER}"
  if [[ -z "$recipient" ]]; then
    echo "Gmail audit requested, but QA_GMAIL_RECIPIENT/EMAIL_HOST_USER is empty." >&2
    smtp_status=2
  else
    cd "$BACKEND_DIR"
    set +e
    .venv/bin/python manage.py smtp_smoke \
      --to "$recipient" \
      --subject "Innovation Hub QA audit" \
      --body "OTP və reset email çatdırılma auditi üçün test məktubu." \
      >"$ARTIFACT_DIR/smtp.log" 2>&1
    smtp_status=$?
    set -e
  fi
fi

if [[ $test_status -ne 0 || $smtp_status -ne 0 ]]; then
  exit 1
fi
