#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_TESTS=0
SKIP_CHECKER=1

for arg in "$@"; do
  case "$arg" in
    --with-tests) WITH_TESTS=1 ;;
    --with-checker) SKIP_CHECKER=0 ;;
    *)
      echo "Unknown option: $arg"
      echo "Usage: $0 [--with-tests] [--with-checker]"
      exit 2
      ;;
  esac
done

cd "$ROOT_DIR/backend"

CMD=(
  python3 manage.py release_readiness
  --target prod
  --require-redis
  --run-token-governance
  --run-health-slo
  --run-performance-smoke
)

if [[ "$SKIP_CHECKER" -eq 1 ]]; then
  CMD+=(--skip-checker)
fi

if [[ "$WITH_TESTS" -eq 1 ]]; then
  CMD+=(--run-tests)
fi

echo "[go-live-gate] ${CMD[*]}"
"${CMD[@]}"

echo "[go-live-gate] PASSED"
