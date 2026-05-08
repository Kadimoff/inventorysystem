# API Documentation (v1)

Last updated: 2026-02-15

## 1. Overview

- Base URL (local): `http://127.0.0.1:7777`
- REST API base: `/api/v1/`
- DRF API base: `/api/v1/drf/`
- GraphQL endpoint: `/api/v1/graphql/`
- API version: `v1`

All API endpoints require authentication.

## 2. Authentication

Supported methods:

1. Django session authentication (browser/login session)
2. Token authentication header

Header format:

```http
Authorization: Token <token_value>
```

Create token:

```bash
python3 manage.py drf_create_token <username>
```

Authentication failure:

- REST/DRF:

```json
{
  "ok": false,
  "error": {
    "code": "authentication_required",
    "message": "Daxil olmaq tələb olunur."
  }
}
```

- GraphQL transport level:

```json
{
  "errors": [
    { "message": "Bu emeliyyat ucun daxil olmaq teleb olunur." }
  ]
}
```

Public auth endpoint (`/api/v1/public/login/`, `/api/v1/public/register/otp/verify/`, `/api/v1/public/register/`) uğurlu cavabında əlavə identity sahələri qaytarılır:

- `role` (`Admin|Operator|Tələbə` daxili mapping)
- `student_status` (qeydiyyat axınında default `Tələbə`)
- `position_title` (backend/admin tərəfindən manual doldurulan vəzifə başlığı, boş ola bilər)

## 3. Contract Standards

### 3.1 REST/DRF response envelope

All JSON API responses use top-level `ok`:

- Success list shape:

```json
{
  "ok": true,
  "meta": {
    "version": "v1",
    "framework": "rest",
    "limit": 50,
    "offset": 0,
    "total": 125
  },
  "items": []
}
```

- Success single-item shape:

```json
{
  "ok": true,
  "meta": { "version": "v1", "framework": "rest" },
  "item": {}
}
```

- Error shape:

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "..."
  }
}
```

Common error examples:

- `permission_denied` (`403`)
- `validation_error` (`400`)
- `not_found` (`404`)

### 3.2 GraphQL error contract

There are two channels:

1. GraphQL-native `errors[]` channel (query/middleware/auth failures):
   - Primary field: `errors[0].message`
   - `extensions.code` is not guaranteed by current backend contract.

2. Mutation business-error channel in data payload:

```json
{
  "data": {
    "createMovement": {
      "ok": false,
      "httpStatus": 403,
      "error": { "code": "permission_denied", "message": "..." }
    }
  }
}
```

### 3.3 Pagination contract

List endpoints use `limit` + `offset`.

Returned `meta` fields:

- `version`
- `limit`
- `offset`
- `total`
- `framework` (DRF/GraphQL list responses include this)

`next_offset` rule (canonical client-side derivation):

- if `offset + limit < total` then `next_offset = offset + limit`
- else `next_offset = null`

### 3.4 Date/time canonical format

- Response timestamps are ISO-8601 strings with timezone offset.
- Recommended request format: full ISO-8601 with timezone, e.g.
  - `2026-02-14T10:30:00Z`
  - `2026-02-14T10:30:00+04:00`
- Audit filters also accept date-only form: `YYYY-MM-DD`.
- Date-only filters are interpreted in server timezone window:
  - start of day for `created_from`
  - end of day for `created_to`
- Current server timezone configuration: `Asia/Baku`.

### 3.5 Rate-limit identity contract

Rate-limit subject selection:

- if request is already authenticated in middleware stage -> `user:<id>`
- otherwise -> `ip:<client_ip>`

Practical note:

- session-authenticated browser requests are user-based
- unauthenticated requests are IP-based
- token-auth requests may be counted in IP bucket before view authentication runs

Rate-limit headers:

- `X-RateLimit-Limit`
- `X-RateLimit-Remaining`
- `Retry-After` (only on `429`)

### 3.6 CSV export contract

CSV endpoints:

- REST: `GET /api/v1/audit/request-logs/?format=csv` (or `export=csv`)
- DRF: `GET /api/v1/drf/audit/request-logs/?export=csv` (or `format=csv`)

Response headers:

- `Content-Type: text/csv; charset=utf-8`
- `Content-Disposition`:
  - REST: `attachment; filename="api_request_logs.csv"`
  - DRF: `attachment; filename="api_request_logs_drf.csv"`

Stable CSV columns:

1. `id`
2. `framework`
3. `endpoint`
4. `method`
5. `request_id`
6. `status_code`
7. `duration_ms`
8. `ip_address`
9. `username`
10. `created_at`

## 4. Permission Keys

Role access is controlled by Role Access Matrix in Settings.

API permission keys:

- `api.products.read`
- `api.movements.write`
- `api.teams.read`
- `api.handover.read`
- `api.handover.write`
- `api.notifications.read`
- `api.notifications.write`
- `api.audit.read`

## 5. REST Endpoints (`/api/v1/`)

### 5.1 `GET /api/v1/` and `GET /api/v1/bootstrap/`

Purpose: frontend bootstrap/entrypoint.

Success example:

```json
{
  "ok": true,
  "meta": { "version": "v1", "framework": "rest" },
  "service": "inventory_system",
  "user": {
    "id": 7,
    "username": "operator1",
    "roles": { "is_admin": false, "is_operator": true, "is_student": false, "is_viewer": false }
  },
  "capabilities": {
    "section_access": { "dashboard": true, "settings": false },
    "api_access": { "api.products.read": true, "api.audit.read": true }
  },
  "endpoints": {
    "products": "http://127.0.0.1:7777/api/v1/products/",
    "movements": "http://127.0.0.1:7777/api/v1/movements/",
    "graphql": "http://127.0.0.1:7777/api/v1/graphql/"
  }
}
```

Error example (`401`):

```json
{
  "ok": false,
  "error": { "code": "authentication_required", "message": "Daxil olmaq tələb olunur." }
}
```

### 5.2 `GET /api/v1/health/`

Permission: any role with at least one API permission.

Success:

```json
{
  "ok": true,
  "version": "v1",
  "service": "inventory_system"
}
```

Error (`403`):

```json
{
  "ok": false,
  "error": { "code": "permission_denied", "message": "Bu əməliyyat üçün icazə yoxdur." }
}
```

### 5.3 `GET /api/v1/products/`

Permission: `api.products.read`

Query params:

- `q`
- `limit` (default `50`, max `200`)
- `offset` (default `0`)

Success (shape):

```json
{
  "ok": true,
  "meta": { "version": "v1", "limit": 50, "offset": 0, "total": 125 },
  "items": [{ "id": 1, "sku": "SKU-1", "name": "Test Product" }]
}
```

### 5.3.a `GET /api/v1/news/` (Backend CMS feed)

Paylaşılan xəbərlər frontendə birbaşa backend CMS modelindən verilir.

Query params:

- `limit` (rola görə maksimum tətbiq olunur)
- `side` (`left|right|all`)
- `q` (title/summary/category üzrə local filter)

Rol limitləri (default):

- `Tələbə`: `12`
- `Operator` (redaktor axını üçün): `20`
- `Admin`: `30`

Success:

```json
{
  "ok": true,
  "meta": {
    "version": "v1",
    "source": "backend-cms",
    "limit": 8,
    "total": 8,
    "role_limit": 12
  },
  "items": [
    {
      "id": "15",
      "title": "Hackathon xəbəri",
      "summary": "Qeydiyyat açıldı",
      "category": "Startup",
      "side": "right",
      "priority": 5
    }
  ]
}
```

### 5.3.b `GET /api/v1/home/spotlight/`

Ana səhifədə hero altında göstərilən media+mətn konteyneri və üzv status siyahısı.

Query params:

- `limit` (default `20`, max `60`) — üzv siyahısı limiti

Success:

```json
{
  "ok": true,
  "meta": { "version": "v1", "total_members": 12, "online_members": 5 },
  "item": {
    "id": 1,
    "title": "Platforma Spotlight",
    "summary": "Qısa mətn",
    "content": "Bu hissə backenddən gəlir.",
    "media_url": "/media/home/spotlight.jpg",
    "updated_at": "2026-02-16T18:45:00+04:00"
  },
  "members": [
    {
      "id": "admin-1",
      "member_type": "admin",
      "full_name": "Platform Admin",
      "role": "Admin",
      "position_title": "Moderator",
      "is_online": true,
      "status_label": "online"
    },
    {
      "id": "student-7",
      "member_type": "student",
      "full_name": "Leyla Qasımova",
      "role": "Tələbə",
      "position_title": "",
      "is_online": false,
      "status_label": "offline"
    }
  ]
}
```

Error (`403`):

```json
{
  "ok": false,
  "error": { "code": "permission_denied", "message": "Bu əməliyyat üçün icazə yoxdur." }
}
```

### 5.4 `GET /api/v1/products/<id>/`

Permission: `api.products.read`

Success (shape):

```json
{
  "ok": true,
  "meta": { "version": "v1" },
  "item": { "id": 1, "sku": "SKU-1", "balances": [], "assignments": [] }
}
```

Error (`404`):

```json
{
  "ok": false,
  "error": { "code": "not_found", "message": "Not found." }
}
```

### 5.5 `POST /api/v1/movements/`

Permission: `api.movements.write`

Request:

```json
{
  "request_id": "req-001",
  "product_id": 1,
  "location": "Esas Anbar",
  "movement_type": "OUT",
  "quantity": "2",
  "delta": null,
  "note": "api test"
}
```

Rules:

- `request_id` required
- `product_id` required
- `movement_type` in `IN|OUT|ADJUST|DEFECT|DEFECT_RETURN`
- non-`ADJUST`: `quantity > 0`
- `ADJUST`: `delta` (or fallback `quantity`) must be non-zero

Success (shape):

```json
{
  "ok": true,
  "meta": { "version": "v1", "request_id": "req-001" },
  "item": {
    "movement_id": 11,
    "product_id": 1,
    "movement_type": "OUT",
    "quantity": "2",
    "balance_after": "3.000"
  }
}
```

Idempotency conflict (`409`):

```json
{
  "ok": false,
  "error": {
    "code": "idempotency_conflict",
    "message": "Bu request_id başqa payload ilə artıq istifadə olunub."
  }
}
```

Validation error (`400`):

```json
{
  "ok": false,
  "error": { "code": "validation_error", "message": "quantity 0-dan böyük olmalıdır." }
}
```

### 5.6 `GET /api/v1/audit/request-logs/`

Permission: `api.audit.read`

Query params:

- `request_id`
- `framework` (`rest|drf|graphql`)
- `endpoint` (contains)
- `status_code` (int)
- `created_from` (ISO datetime or `YYYY-MM-DD`)
- `created_to` (ISO datetime or `YYYY-MM-DD`)
- `order` (`asc|desc`)
- `limit`, `offset`
- CSV export: `format=csv` or `export=csv`

Success (JSON shape):

```json
{
  "ok": true,
  "meta": { "version": "v1", "limit": 50, "offset": 0, "total": 1 },
  "items": [{ "request_id": "req-001", "framework": "rest", "status_code": 200 }]
}
```

Validation error (`400`):

```json
{
  "ok": false,
  "error": { "code": "validation_error", "message": "order yanlışdır. asc və ya desc olmalıdır." }
}
```

### 5.7 `GET /api/v1/community/students/`

Permission: authenticated user with API read.

Query params:

- `q` (name/faculty/email/skill üzrə axtarış)
- `limit`, `offset`

Success (shape):

```json
{
  "ok": true,
  "meta": { "version": "v1", "limit": 20, "offset": 0, "total": 2 },
  "items": [
    {
      "id": 12,
      "full_name": "Leyla Qasımova",
      "skills": [{ "name": "Python", "level": "ADVANCED" }],
      "is_active": true,
      "is_online": true
    }
  ]
}
```

### 5.8 `GET /api/v1/community/channels/`, `POST /api/v1/community/channels/`, `PATCH|DELETE /api/v1/community/channels/<id>/`

- `GET`: aktiv kanalların siyahısı
- `POST`: yeni kanal yaratmaq (`name`, `description`)
- `PATCH`: kanal adı/təsviri/slug yenilə (yalnız `Admin`)
- `DELETE`: kanalı sil (yalnız `Admin`)

Create success:

```json
{
  "ok": true,
  "meta": { "version": "v1" },
  "item": { "id": 3, "name": "ai-lab", "slug": "ai-lab", "description": "" }
}
```

### 5.9 `GET /api/v1/community/topics/`

Kanal daxilində mövzu saylarını qaytarır (frontend topic sidebar üçün).

Query params:

- `channel_id` (optional)

Success:

```json
{
  "ok": true,
  "meta": { "version": "v1", "total": 7 },
  "items": [
    { "key": "all", "label": "Hamısı", "count": 9 },
    { "key": "ai", "label": "Süni İntellekt", "count": 3 }
  ]
}
```

### 5.10 `GET /api/v1/community/forum-posts/` and `POST /api/v1/community/forum-posts/`

Query params (`GET`):

- `channel_id`
- `topic` (`all|general|ai|frontend|startup|data|hardware`)
- `limit`, `offset`

Create body (`POST`):

- `content`
- `image` (multipart, optional)
- `channel_id` (optional)
- `topic_key` (optional, default `general`)
- `parent_id` (reply üçün)

Response item fields:

- `topic_key`
- `topic_label`
- `channel_name`
- `can_delete` (post sahibi və admin üçün `true`)

Example list row:

```json
{
  "id": 44,
  "content": "AI workshop linki",
  "topic_key": "ai",
  "topic_label": "Süni İntellekt",
  "channel_id": 3,
  "channel_name": "ai-lab",
  "can_delete": true,
  "replies": []
}
```

### 5.11 `DELETE /api/v1/community/forum-posts/<id>/`

Forum post silmə endpointi.

- İcazə: post müəllifi və ya admin
- Uğurlu cavab:

```json
{
  "ok": true,
  "meta": { "version": "v1" },
  "item": { "id": 44, "deleted": true }
}
```

- `403`:

```json
{
  "ok": false,
  "error": { "code": "permission_denied", "message": "Bu postu silmək üçün icazə yoxdur." }
}
```

### 5.12 `POST /api/v1/community/presence/heartbeat/`

Real-time online status üçün heartbeat endpointi.

- Frontend bu endpointi periodik çağırır (məs: 10-20 saniyə).
- `community/students` cavabındakı `is_online` bu heartbeat TTL pəncərəsinə əsasən hesablanır.

Success:

```json
{
  "ok": true,
  "meta": { "version": "v1" },
  "item": { "student_id": 12, "is_online": true, "ttl_seconds": 75 }
}
```

## 6. DRF Endpoints (`/api/v1/drf/`)

### 6.1 `GET /api/v1/drf/bootstrap/`

Same as REST bootstrap, with `meta.framework = "drf"`.

### 6.2 `GET /api/v1/drf/health/`

Permission: `api.products.read` guard.

Success:

```json
{
  "ok": true,
  "meta": { "version": "v1", "framework": "drf" }
}
```

### 6.3 `GET /api/v1/drf/products/`

Permission: `api.products.read`

Query params: `q`, `limit`, `offset`

Success list envelope same contract as REST with `meta.framework = "drf"`.

### 6.4 `GET /api/v1/drf/products/<id>/`

Permission: `api.products.read`

Success item envelope same contract as REST with `meta.framework = "drf"`.

### 6.5 `POST /api/v1/drf/movements/`

Permission: `api.movements.write`

Body fields:

- `request_id` (required, max 64)
- `product_id` (required)
- `location` (optional, default `Esas Anbar`)
- `movement_type` (required)
- `quantity` (required for non-`ADJUST`)
- `delta` (required for `ADJUST`, or non-zero fallback from quantity)
- `note` (optional)

Error envelope remains:

```json
{
  "ok": false,
  "error": { "code": "validation_error", "message": { "quantity": ["..."] } }
}
```

### 6.6 `GET /api/v1/drf/audit/request-logs/`

Permission: `api.audit.read`

Same filter contract as REST.

CSV export: `export=csv` (or `format=csv`).

## 7. GraphQL API (`/api/v1/graphql/`)

Auth required (session or token).

GraphiQL UI is enabled only when `DEBUG=True`.

### 7.1 Query operations

- `health`
- `capabilities`
- `products(q, limit, offset)`
- `product(id)`
- `teams(q, limit, offset)`
- `teamRequests(status, mineOnly, limit, offset)`
- `handoverAssignments(status, teamId, limit, offset)`
- `notifications(unreadOnly, limit, offset)`
- `apiRequestLogs(requestId, framework, endpoint, statusCode, createdFrom, createdTo, order, limit, offset)`

### 7.2 Mutation operations

- `createTeamRequest(input: TeamRequestCreateInput!)`
- `reviewTeamRequest(input: TeamRequestReviewInput!)` (admin)
- `createTeam(input: TeamCreateInput!)` (admin)
- `createMovement(input: MovementCreateInput!)`
- `markNotificationsRead(input: NotificationsMarkReadInput)`
- `handoverReturn(input: HandoverReturnInput!)`
- `createHandover(input: HandoverCreateInput!)`

### 7.3 GraphQL input types

`MovementCreateInput`:

- `requestId: String!`
- `productId: Int!`
- `location: String = "Esas Anbar"`
- `movementType: String = "OUT"`
- `quantity: String`
- `delta: String`
- `note: String = ""`

`TeamCreateInput`:

- `name: String!`
- `startupNames: String = ""`
- `description: String = ""`
- `studentNames: [String!] = []`

`TeamRequestCreateInput`:

- `name: String!`
- `startupNames: String = ""`
- `description: String = ""`
- `studentNames: [String!] = []`

`TeamRequestReviewInput`:

- `requestId: Int!`
- `decision: String!` (`APPROVE|REJECT`)
- `reviewNote: String = ""`

`NotificationsMarkReadInput`:

- `ids: [Int]`

`HandoverReturnInput`:

- `assignmentId: Int!`
- `returnQty: String`

`HandoverCreateInput`:

- `teamId: Int!`
- `requestId: String`
- `location: String = "Esas Anbar"`
- `note: String = ""`
- `items: [HandoverCreateItemInput!]!`

`HandoverCreateItemInput`:

- `productId: Int!`
- `quantity: String!`
- `note: String = ""`

### 7.4 GraphQL query example

```graphql
query BootstrapData {
  capabilities {
    roles { isAdmin isOperator isStudent }
    apiPermissions { key allowed }
    webSections { key allowed }
  }
  products(limit: 10, offset: 0) {
    meta { total limit offset }
    items { id sku name stockOnHand }
  }
}
```

### 7.5 GraphQL mutation example

```graphql
mutation Move($input: MovementCreateInput!) {
  createMovement(input: $input) {
    ok
    httpStatus
    meta { requestId }
    item { movementId productId movementType quantity balanceAfter }
    error { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "requestId": "gql-req-1",
    "productId": 1,
    "location": "Esas Anbar",
    "movementType": "OUT",
    "quantity": "3"
  }
}
```

GraphQL query-level error sample:

```json
{
  "errors": [
    { "message": "Bu emeliyyat ucun icaze yoxdur." }
  ],
  "data": null
}
```

## 8. Error Code Catalog

- `authentication_required`
- `permission_denied`
- `validation_error`
- `not_found`
- `idempotency_conflict`
- `rate_limited`

## 9. Frontend Integration Flow (Recommended)

1. Call `GET /api/v1/` once at app start.
2. Store:
   - `user`
   - `capabilities.section_access`
   - `capabilities.api_access`
   - `endpoints`
3. Render menu/actions based on permission maps.
4. Use URL values in `endpoints` to avoid hardcoded routes.
5. Send `X-Request-ID` for client tracing and retry safety.
