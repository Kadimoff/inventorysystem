# M3 API-Ready (Completed)

## Nələr Əlavə Edildi
- `api/v1` endpoint-lər:
  - `GET /api/v1/health/`
  - `GET /api/v1/products/`
  - `GET /api/v1/products/<id>/`
  - `POST /api/v1/movements/`
- Standart API cavab formatı:
  - Uğurlu: `{ ok: true, meta, item/items }`
  - Xəta: `{ ok: false, error: { code, message } }`

## Idempotency
- `POST /api/v1/movements/` üçün `request_id` tələb olunur.
- Eyni `request_id` + eyni payload:
  - əvvəlki cavab qaytarılır, əməliyyat təkrarlanmır.
- Eyni `request_id` + fərqli payload:
  - `409 idempotency_conflict`
- Saxlama cədvəli:
  - `ApiIdempotencyKey`

## Permission Qaydası
- `api read`:
  - Admin, Operator, Viewer
- `api write` (`movements`):
  - Admin, Operator

## Serializer-Friendly DTO istiqaməti
- Məhsul endpoint-ləri aşağıdakı açarlarla sabit payload qaytarır:
  - `id`, `sku`, `name`, `unit`, `price_azn`
  - `stock_on_hand`, `in_use`, `defect`, `registered_total`
- DRF keçidində eyni açarlar serializer contract kimi istifadə oluna bilər.

## Versioning Plan
- URL versioning aktivdir: `/api/v1/...`
- Növbəti mərhələ:
  1. DRF əlavə et.
  2. Eyni contract ilə serializer/viewset-lərə keç.
  3. `v2` üçün deprecation header siyasəti əlavə et.
- DRF qatında paralel endpoint-lər:
  - `GET /api/v1/drf/health/`
  - `GET /api/v1/drf/products/`
  - `GET /api/v1/drf/products/<id>/`
  - `POST /api/v1/drf/movements/`
  - Bu qat serializer + APIView ilə qurulub.
