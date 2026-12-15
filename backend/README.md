# Inventory MVP (Django)

## Qısa təsvir
- PostgreSQL əsaslı inventory backend.
- Admin panel hazırdır.
- Dashboard və Excel/CSV import var.
- Movement history saxlanır.

## Qurulum
```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Local SMTP + LAN (OTP real email)
`.env.local` faylı avtomatik yüklənir. Bir dəfə qurun:

```bash
cp .env.local.example .env.local
```

Sonra `.env.local` içində:
- `DJANGO_ALLOWED_HOSTS` və `DJANGO_CSRF_TRUSTED_ORIGINS` dəyərlərindəki `192.168.1.70` IP-ni öz lokal IP-nizlə əvəz edin.
- SMTP üçün `EMAIL_HOST_USER` və `EMAIL_HOST_PASSWORD` (app password) doldurun.

SMTP smoke testi:
```bash
python3 manage.py smtp_smoke --to your_mail@example.com
```

Uğurlu olarsa OTP real inbox-a gedəcək.

## PostgreSQL
Mühit dəyişənlərini verin:
```
DB_ENGINE=postgres
DB_NAME=inventory
DB_USER=inventory
DB_PASSWORD=yourpass
DB_HOST=localhost
DB_PORT=5432
```

Alternativ (tək sətir connection string):
```bash
DATABASE_URL=postgresql://inventory:yourpass@localhost:5432/inventory
```

Əlavə DB parametrləri:
```bash
DB_CONN_MAX_AGE=120
DB_ATOMIC_REQUESTS=1
```

Redis cache/rate-limit backend aktiv etmək:
```bash
REDIS_URL=redis://127.0.0.1:6379/1
REDIS_KEY_PREFIX=inventory
REDIS_DEFAULT_TIMEOUT=300
```

API CORS (frontend domain-ləri):
```bash
API_CORS_ALLOWED_ORIGINS=https://frontend.example.com,https://admin.example.com
API_CORS_ALLOW_CREDENTIALS=1
API_CORS_ALLOW_METHODS=GET,POST,PUT,PATCH,DELETE,OPTIONS
API_CORS_ALLOW_HEADERS=Authorization,Content-Type,X-Request-ID,X-CSRFToken
API_CORS_EXPOSE_HEADERS=X-RateLimit-Limit,X-RateLimit-Remaining,Retry-After
```

Production security toggle-ları:
```bash
SESSION_COOKIE_SECURE=1
CSRF_COOKIE_SECURE=1
SECURE_SSL_REDIRECT=1
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=1
SECURE_HSTS_PRELOAD=1
```

## Toplu import
Şablon kolonları:
- `sku` (yoxdursa, `name` SKU kimi istifadə olunur)
- `name`
- `unit`
- `price`
- `category`
- `location`
- `quantity`

`/import/` səhifəsindən yüklə.

## Movement qaydası
- Import mode = `ADJUST`: stok rəqəmi set edilir, fərq movement kimi yazılır.
- Import mode = `IN`: stokun üstünə əlavə edilir.

## API
Yeganə API səthi `/api/v2/`-dir (Next.js tələbə portalı üçün, JWT + rotasiya olunan
refresh cookie). Qeydiyyat, email OTP, refresh və şifrə yeniləmə axını üçün bax:
`../docs/STUDENT_PORTAL_API_V2.md`.

- Health: `GET /api/v2/health/` (auth tələb etmir)
- Schema: `GET /api/v2/`

Köhnə REST v1 (`/api/v1/...`), DRF (`/api/v1/drf/...`) və GraphQL (`/api/v1/graphql/`)
səthləri 2026-12-16-da silinib; bu yollar indi `404` qaytarır. Operator və admin işi
server-rendered web interfeysdən gedir, rol icazələri `Settings` səhifəsindən idarə olunur.

## API Rate Limit + Audit Log
- API sorğuları üçün default limit: dəqiqədə `120` sorğu (user/ip üzrə).
- `429` cavabında `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After` header-ları qaytarılır.
- Bütün `/api/` sorğuları `ApiRequestLog` cədvəlinə yazılır.
- Son 10 sorğu `Settings` səhifəsindəki `Son API Sorğuları` cədvəlində görünür;
  tam siyahı Django admin-də `ApiRequestLog` bölməsindədir.

Mühit dəyişənləri:
```bash
API_RATE_LIMIT_PER_MINUTE=120
API_AUDIT_LOG_ENABLED=1
API_REQUEST_LOG_RETENTION_DAYS=30
API_IDEMPOTENCY_RETENTION_DAYS=30
AUDIT_LOG_RETENTION_DAYS=365
API_HEALTH_SLO_ITERATIONS=3
API_HEALTH_SLO_MAX_AVG_MS=800
API_HEALTH_SLO_MAX_P95_MS=1200
API_HEALTH_SLO_MAX_ERROR_RATE=0
```

## CI Smoke Pipeline
Lokalda CI smoke mərhələsini bir komanda ilə işə salmaq:
```bash
python3 manage.py ci_smoke
```

Variantlar:
```bash
python3 manage.py ci_smoke --skip-checker
python3 manage.py ci_smoke --skip-tests
python3 manage.py ci_smoke --tests warehouse.tests.test_api_v2_portal --verbosity 2
```

Repository-də enterprise workflow əlavə olunub:
- `.github/workflows/ci-smoke.yml`
- Job 1: PostgreSQL smoke

Release gate (go-live readiness):
```bash
python3 manage.py release_readiness --target dev --skip-checker
python3 manage.py release_readiness --target prod --require-redis
```

Release gate optional mərhələlər:
```bash
python3 manage.py release_readiness --target prod --require-redis --run-performance-smoke \
  --performance-iterations 10 --performance-max-avg-ms 800 --performance-max-p95-ms 1200
python3 manage.py release_readiness --target prod --require-redis --run-health-slo
```

## Production Stack (Docker Compose)
Ən sürətli enterprise rollout:
```bash
cp .env.production.example .env.production
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

Deploy runbook:
- `DEPLOYMENT.md`

Köhnə API loglarını təmizləmək:
```bash
python3 manage.py cleanup_api_request_logs --days 30
```

Governance retention policy command-u:
```bash
python3 manage.py enforce_governance_retention --dry-run
python3 manage.py enforce_governance_retention --api-days 30 --idempotency-days 30 --audit-days 365
```

Health/readiness SLO gate (`/api/v2/health/` yoxlanılır):
```bash
python3 manage.py health_slo_gate
python3 manage.py health_slo_gate --iterations 5 --max-avg-ms 800 --max-p95-ms 1200 --max-error-rate 0.01
```

Performance smoke command-u (default: təsdiqlənmiş probe tələbənin JWT-si ilə `/api/v2/products/?limit=10`):
```bash
python3 manage.py performance_smoke --iterations 5
python3 manage.py performance_smoke --iterations 10 --max-avg-ms 800 --max-p95-ms 1200
```

Orphan assignment-ləri (product silinib, assignment aktiv qalıb) təhlükəsiz bağlama:
```bash
python3 manage.py repair_orphan_assignments
python3 manage.py repair_orphan_assignments --apply
```

Tarixi (already returned/damaged) orphan row-ları da marker ilə normallaşdırmaq:
```bash
python3 manage.py repair_orphan_assignments --include-closed --apply
python3 manage.py repair_orphan_assignments --include-closed --fix-returned-at --apply
```

QA audit fixture-ları (`seed_qa_audit`) QA hesablarının parolunu sıfırlayır. Komanda yalnız
`DEBUG=True` olanda və ya açıq `--allow-non-debug` bayrağı ilə işləyir. Yazmazdan əvvəl hədəf
bazanı (`NAME/HOST/PORT`, parol yox) çap edir. Ətraflı: `../docs/qa/README.md`.
```bash
python3 manage.py seed_qa_audit
python3 manage.py seed_qa_audit --allow-non-debug   # DEBUG=False, yalnız disposable QA bazası
```
