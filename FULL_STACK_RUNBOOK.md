# Inventory System Runbook

Son yenilənmə: 2026-07-14

## Lokal Python serveri

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.local.example .env.local
python3 manage.py migrate
python3 manage.py runserver 0.0.0.0:7777
```

Panel: `http://127.0.0.1:7777/`

## Docker stack

```bash
cp .env.fullstack.example .env.fullstack
./scripts/start_fullstack.sh
```

Stack yalnız PostgreSQL, Redis və Django backend servislərindən ibarətdir.

Dayandırmaq üçün:

```bash
docker compose -f docker-compose.fullstack.yml --env-file .env.fullstack down
```

## Yoxlamalar

```bash
cd backend
python3 manage.py check
python3 manage.py makemigrations --check --dry-run
python3 manage.py test --noinput
```
