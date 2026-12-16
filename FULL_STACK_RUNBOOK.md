# Inventory System Runbook

Son yenilənmə: 2026-12-16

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

PostgreSQL tələb olunur (SQLite dəstəklənmir). `.env.local`-dakı `DATABASE_URL` və ya `DB_*` işləyən bazaya baxmalıdır.

## Lokal frontend (tələbə portalı)

```bash
cd frontend
npm ci
NEXT_PUBLIC_API_BASE_URL=http://localhost:7777/api/v2 npm run dev
# və ya yüngül production rejimi:
NEXT_PUBLIC_API_BASE_URL=http://localhost:7777/api/v2 npm run build && npm run start
```

Portal: `http://localhost:3000/`. `localhost` istifadə edin, `127.0.0.1` yox: auth cookie-ləri hosta bağlıdır. `NEXT_PUBLIC_API_BASE_URL` build zamanı koda yazılır, dəyişəndən sonra yenidən build lazımdır.

## Docker stack

```bash
cp .env.fullstack.example .env.fullstack
./scripts/start_fullstack.sh
```

Stack PostgreSQL, Redis, Django backend və Next.js frontend servislərindən ibarətdir.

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

cd ../frontend
npm run lint && npm run typecheck
npx playwright test --project=chromium-desktop
```

nginx arxasında `TRUSTED_PROXY_COUNT=1` qoyun, yoxsa bütün müştərilər bir rate-limit bucket-ini paylaşır.
