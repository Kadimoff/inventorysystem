# Inventory API v1

Son yenilənmə: 2026-07-14

Base URL: `/api/v1/`

Auth session və ya `Authorization: Token <token>` ilə işləyir. Public auth
endpoint-ləri:

- `POST /api/v1/public/login/`
- `POST /api/v1/public/login/otp/request/`
- `POST /api/v1/public/login/otp/verify/`
- `POST /api/v1/public/register/otp/request/`
- `POST /api/v1/public/register/otp/verify/`
- `POST /api/v1/public/register/`

Əsas inventory endpoint-ləri:

- `GET /api/v1/` — capability və endpoint bootstrap.
- `GET /api/v1/products/`
- `GET /api/v1/products/<id>/`
- `GET /api/v1/product-categories/`
- `POST /api/v1/movements/`
- `GET|POST /api/v1/product-requests/`
- `GET /api/v1/audit/request-logs/`

CMS:

- `GET /api/v1/news/`
- `GET /api/v1/media/`
- `GET /api/v1/home/spotlight/`
- `GET|PATCH /api/v1/cms/home/spotlight/`
- `GET|POST /api/v1/cms/media/`
- `GET|POST /api/v1/cms/news-categories/`
- `GET|POST /api/v1/cms/news/`

Digər API səthləri:

- DRF: `/api/v1/drf/`
- GraphQL: `/api/v1/graphql/`

Həqiqi endpoint kataloqu authenticated `GET /api/v1/` cavabında qaytarılır.
