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

upsert_env_var() {
  local key="$1"
  local value="$2"
  if grep -qE "^${key}=" "$ENV_FILE"; then
    sed -i "s|^${key}=.*|${key}=${value}|" "$ENV_FILE"
  else
    printf '\n%s=%s\n' "$key" "$value" >> "$ENV_FILE"
  fi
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

MATRIX_ENABLED_RAW="$(read_env_var MATRIX_ENABLED)"
MATRIX_ENABLED_NORMALIZED="$(echo "${MATRIX_ENABLED_RAW:-0}" | tr '[:upper:]' '[:lower:]')"
MATRIX_PROFILE_ENABLED=0
if [[ "$MATRIX_ENABLED_NORMALIZED" == "1" || "$MATRIX_ENABLED_NORMALIZED" == "true" || "$MATRIX_ENABLED_NORMALIZED" == "yes" || "$MATRIX_ENABLED_NORMALIZED" == "on" ]]; then
  MATRIX_PROFILE_ENABLED=1
fi

FORCE_BUILD_RAW="$(read_env_var FULLSTACK_FORCE_BUILD)"
FORCE_BUILD_NORMALIZED="$(echo "${FORCE_BUILD_RAW:-0}" | tr '[:upper:]' '[:lower:]')"
FORCE_BUILD=0
if [[ "$FORCE_BUILD_NORMALIZED" == "1" || "$FORCE_BUILD_NORMALIZED" == "true" || "$FORCE_BUILD_NORMALIZED" == "yes" || "$FORCE_BUILD_NORMALIZED" == "on" ]]; then
  FORCE_BUILD=1
fi

UP_ARGS=(-d)
if [[ "$FORCE_BUILD" -eq 1 ]]; then
  UP_ARGS+=(--build)
fi

if [[ "$MATRIX_PROFILE_ENABLED" -eq 1 ]]; then
  if [[ -z "$(read_env_var MATRIX_SHARED_SECRET)" ]]; then
    GENERATED_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
    upsert_env_var MATRIX_SHARED_SECRET "$GENERATED_SECRET"
    echo "[start-fullstack] MATRIX_SHARED_SECRET avtomatik yaradıldı."
  fi
  if [[ -z "$(read_env_var MATRIX_PASSWORD_PEPPER)" ]]; then
    GENERATED_PEPPER="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
    upsert_env_var MATRIX_PASSWORD_PEPPER "$GENERATED_PEPPER"
    echo "[start-fullstack] MATRIX_PASSWORD_PEPPER avtomatik yaradıldı."
  fi

  echo "[start-fullstack] Matrix profili aktivdir. Synapse config generate edilir..."
  docker compose "${COMPOSE_ARGS[@]}" --profile matrix run --rm synapse generate

  MATRIX_SHARED_SECRET_VALUE="$(read_env_var MATRIX_SHARED_SECRET)"
  docker compose "${COMPOSE_ARGS[@]}" --profile matrix run --rm --entrypoint sh synapse -lc "
    if grep -q '^registration_shared_secret:' /data/homeserver.yaml; then
      sed -i 's|^registration_shared_secret:.*|registration_shared_secret: \"${MATRIX_SHARED_SECRET_VALUE}\"|' /data/homeserver.yaml
    else
      printf '\nregistration_shared_secret: \"%s\"\n' \"${MATRIX_SHARED_SECRET_VALUE}\" >> /data/homeserver.yaml
    fi
  "
  echo "[start-fullstack] Synapse registration_shared_secret yeniləndi."

  docker compose "${COMPOSE_ARGS[@]}" --profile matrix up "${UP_ARGS[@]}" db redis backend synapse
else
  docker compose "${COMPOSE_ARGS[@]}" up "${UP_ARGS[@]}" db redis backend
fi

docker compose "${COMPOSE_ARGS[@]}" ps

BACKEND_PORT_VALUE="$(read_env_var BACKEND_PORT)"
MATRIX_PORT_VALUE="$(read_env_var MATRIX_PORT)"
echo "[start-fullstack] Backend:  http://127.0.0.1:${BACKEND_PORT_VALUE:-7777}"
if [[ "$MATRIX_PROFILE_ENABLED" -eq 1 ]]; then
  echo "[start-fullstack] Synapse:  http://127.0.0.1:${MATRIX_PORT_VALUE:-8008}"
fi
