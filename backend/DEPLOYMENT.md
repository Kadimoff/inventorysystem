# Production Deployment Runbook

## 1) Prepare environment
```bash
cp .env.production.example .env.production
```

Update `.env.production`:
- `DJANGO_SECRET_KEY` (minimum 50 simvol, random və unikal)
- `DJANGO_ALLOWED_HOSTS`
- `DJANGO_CSRF_TRUSTED_ORIGINS`
- `POSTGRES_PASSWORD` (default yoxdur, mütləq verilməlidir)

## 2) Build and start stack
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

Config smoke üçün nümunə env-lə parse yoxlaması:
```bash
BACKEND_ENV_FILE=.env.production.example \
docker compose -f docker-compose.prod.yml --env-file .env.production.example config
```

Services:
- `web` (Django + Gunicorn)
- `db` (PostgreSQL 16)
- `redis` (cache + rate-limit backend)
- `nginx` (reverse proxy + static/media)

## 3) Post-deploy checks
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production ps
docker compose -f docker-compose.prod.yml --env-file .env.production logs -f web
```

Optional smoke command inside container:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web python manage.py ci_smoke --skip-tests
```

Governance retention dry-run:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web \
  python manage.py enforce_governance_retention --dry-run --api-days 30 --idempotency-days 30 --audit-days 365
```

Token lifecycle governance dry-run:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web \
  python manage.py enforce_token_lifecycle --dry-run --max-age-days 180 --inactive-days 90
```

Release readiness gate:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web \
  python manage.py release_readiness --target prod --require-redis --skip-checker
```

Release gate test mərhələsi aktiv ediləndə test bazası default olaraq `keepdb` ilə təkrar istifadə olunur ki, automation interaktiv təsdiqdə dayanmasın:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web \
  python manage.py release_readiness --target prod --require-redis --skip-checker --run-tests
```

Performance smoke (optional):
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web \
  python manage.py performance_smoke --iterations 10 --max-avg-ms 800 --max-p95-ms 1200
```

Health/readiness SLO gate:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web \
  python manage.py health_slo_gate --iterations 5 --max-avg-ms 800 --max-p95-ms 1200 --max-error-rate 0.01
```

## 4) Admin bootstrap
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec web python manage.py createsuperuser
```

## 5) Update release
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production pull
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

## 6) Backup and restore basics
Database backup:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec db \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup.sql
```

Database restore:
```bash
cat backup.sql | docker compose -f docker-compose.prod.yml --env-file .env.production exec -T db \
  psql -U "$POSTGRES_USER" "$POSTGRES_DB"
```

## 7) TLS/HTTPS note
This stack exposes HTTP on `NGINX_PORT` (default `80`).
For public production, place this behind TLS termination (load balancer/reverse proxy) or extend nginx with certificates.

## 8) Root-level automation (workspace)

Repository root-da iki əlavə script var:

- `./scripts/full_stack_smoke.sh`: backend + frontend build/check
- `./scripts/go_live_gate.sh`: release_readiness enterprise gate
