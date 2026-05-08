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

## GraphQL API (Web Interface)
- Endpoint: `/api/v1/graphql/`
- Giriş üçün session login və ya `Token` auth istifadə edilə bilər.
- Lokalda:
```bash
python3 manage.py migrate
python3 manage.py runserver
```
- Sonra brauzerdə açın:
`http://127.0.0.1:8000/api/v1/graphql/`

Qeyd:
- GraphiQL UI `DEBUG=True` olduqda görünür.
- API icazələri `Settings` səhifəsindəki `Role Access Matrix (Web + API)` hissəsindən idarə olunur.
- `createMovement` və `createHandover` mutation-larında `requestId` istifadə edərək idempotent çağırış etmək mümkündür.

## API Auth (Frontend üçün)
Token yaratmaq:
```bash
python3 manage.py drf_create_token <username>
```

Sorğu nümunəsi:
```bash
curl -H "Authorization: Token <token>" http://127.0.0.1:8000/api/v1/products/
```

GraphQL üçün də eyni header istifadə olunur:
```bash
curl -X POST \
  -H "Content-Type: application/json" \
  -H "Authorization: Token <token>" \
  -d '{"query":"{ products(limit:10, offset:0){ meta{ total } } }"}' \
  http://127.0.0.1:8000/api/v1/graphql/
```

Frontend bootstrap endpoint-ləri (ilk yükləmə üçün):
- REST entrypoint: `/api/v1/` (və ya `/api/v1/bootstrap/`)
- DRF entrypoint: `/api/v1/drf/bootstrap/`

Bu endpoint-lər aşağıdakıları bir cavabda verir:
- istifadəçi/rol məlumatı
- `web` və `api` icazə xəritəsi
- əsas API linkləri (`health`, `products`, `movements`, `graphql`, `audit_request_logs`)

## API Rate Limit + Audit Log
- API sorğuları üçün default limit: dəqiqədə `120` sorğu (user/ip üzrə).
- `429` cavabında `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After` header-ları qaytarılır.
- Bütün `/api/` sorğuları `ApiRequestLog` cədvəlinə yazılır.
- Ops endpoint-lər:
  - REST: `/api/v1/audit/request-logs/`
  - DRF: `/api/v1/drf/audit/request-logs/`
  - GraphQL query: `apiRequestLogs`
- Dəstək olunan filter-lər:
  - `request_id`, `framework`, `endpoint`, `status_code`
  - `created_from`, `created_to` (ISO datetime və ya `YYYY-MM-DD`)
  - `order=asc|desc`
- CSV export:
  - REST: `/api/v1/audit/request-logs/?format=csv` (və ya `export=csv`)
  - DRF: `/api/v1/drf/audit/request-logs/?export=csv`

Mühit dəyişənləri:
```bash
API_RATE_LIMIT_PER_MINUTE=120
API_AUDIT_LOG_ENABLED=1
API_REQUEST_LOG_RETENTION_DAYS=30
API_IDEMPOTENCY_RETENTION_DAYS=30
API_TOKEN_MAX_AGE_DAYS=180
API_TOKEN_INACTIVITY_DAYS=90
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
python3 manage.py ci_smoke --tests warehouse.tests.test_api_token_auth --verbosity 2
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
python3 manage.py release_readiness --target prod --require-redis --run-token-governance --run-health-slo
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

Token lifecycle governance (API auth token-ləri):
```bash
python3 manage.py enforce_token_lifecycle --dry-run
python3 manage.py enforce_token_lifecycle --max-age-days 180 --inactive-days 90
```

Profile embedding maintenance:
```bash
python3 manage.py backfill_profile_embeddings --dry-run
python3 manage.py backfill_profile_embeddings --limit 500
python3 manage.py rebuild_profile_embeddings --limit 1000
python3 manage.py audit_profile_visibility
```

Health/readiness SLO gate:
```bash
python3 manage.py health_slo_gate
python3 manage.py health_slo_gate --iterations 5 --max-avg-ms 800 --max-p95-ms 1200 --max-error-rate 0.01
```

Performance smoke command-u:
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

## GraphQL Contract Export
Frontend codegen və contract freeze üçün:
```bash
python3 manage.py export_graphql_schema
```

Bu komanda aşağıdakı faylları yaradır:
- `docs/graphql/schema.graphql`
- `docs/graphql/schema.introspection.json`

Yalnız SDL çıxarmaq üçün:
```bash
python3 manage.py export_graphql_schema --no-json
```
