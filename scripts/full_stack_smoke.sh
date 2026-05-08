#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKIP_BACKEND_TESTS=0

for arg in "$@"; do
  case "$arg" in
    --skip-backend-tests) SKIP_BACKEND_TESTS=1 ;;
    *)
      echo "Unknown option: $arg"
      echo "Usage: $0 [--skip-backend-tests]"
      exit 2
      ;;
  esac
done

echo "[full-stack-smoke] backend checks..."
cd "$ROOT_DIR/backend"
python3 manage.py check
python3 manage.py makemigrations --check

if [[ "$SKIP_BACKEND_TESTS" -eq 0 ]]; then
  echo "[full-stack-smoke] backend tests..."
  python3 manage.py test
else
  echo "[full-stack-smoke] backend tests skipped."
fi

echo "[full-stack-smoke] all selected checks passed."
