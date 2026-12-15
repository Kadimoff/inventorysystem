#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$ROOT_DIR/docker-compose.fullstack.yml"
ENV_FILE="$ROOT_DIR/.env.fullstack"
COMPOSE_ARGS=(-f "$COMPOSE_FILE" --env-file "$ENV_FILE")

read_env_var() {
  local key="$1"
  local value
  value="$(grep -E "^${key}=" "$ENV_FILE" | tail -n 1 | cut -d '=' -f2- || true)"
  value="${value%\"}"
  value="${value#\"}"
  echo "$value"
}

if [[ ! -f "$ENV_FILE" ]]; then
  if [[ -f "$ROOT_DIR/.env.fullstack.example" ]]; then
    cp "$ROOT_DIR/.env.fullstack.example" "$ENV_FILE"
    echo "[start-fullstack] .env.fullstack yaradıldı (.env.fullstack.example-dən)."
  else
    echo "[start-fullstack] .env.fullstack tapılmadı."
    exit 1
  fi
fi

cd "$ROOT_DIR"

FORCE_BUILD_RAW="$(read_env_var FULLSTACK_FORCE_BUILD)"
FORCE_BUILD_NORMALIZED="$(echo "${FORCE_BUILD_RAW:-0}" | tr '[:upper:]' '[:lower:]')"
UP_ARGS=(-d)
if [[ "$FORCE_BUILD_NORMALIZED" == "1" || "$FORCE_BUILD_NORMALIZED" == "true" || "$FORCE_BUILD_NORMALIZED" == "yes" || "$FORCE_BUILD_NORMALIZED" == "on" ]]; then
  UP_ARGS+=(--build)
fi

docker compose "${COMPOSE_ARGS[@]}" up "${UP_ARGS[@]}" db redis backend frontend
docker compose "${COMPOSE_ARGS[@]}" ps

BACKEND_PORT_VALUE="$(read_env_var BACKEND_PORT)"
echo "[start-fullstack] Inventory backend: http://127.0.0.1:${BACKEND_PORT_VALUE:-7777}"
FRONTEND_PORT_VALUE="$(read_env_var FRONTEND_PORT)"
echo "[start-fullstack] Tələbə portalı: http://127.0.0.1:${FRONTEND_PORT_VALUE:-3000}"
