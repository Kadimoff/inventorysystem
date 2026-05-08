# GraphQL API İstifadə Sənədi (v1)

Son yenilənmə: 2026-02-15

## 1. Giriş

- Endpoint: `/api/v1/graphql/`
- HTTP metodu: `POST`
- Content-Type: `application/json`
- API versiyası: `v1`
- Auth məcburidir (session və ya token)

GraphiQL web interfeysi yalnız `DEBUG=True` olduqda açıqdır.

Qeyd: İcma/forum mövzuları hazırda REST endpoint-lərlə idarə olunur:

- `GET /api/v1/community/topics/`
- `GET /api/v1/community/forum-posts/?topic=ai`
- `POST /api/v1/community/forum-posts/` (`topic_key` ilə)
- `DELETE /api/v1/community/forum-posts/<id>/` (owner/admin)
- `POST /api/v1/community/presence/heartbeat/` (online status üçün)
- `GET /api/v1/news/` (backend CMS xəbərləri, rol limitli)

## 2. Auth

Dəstəklənən auth modelləri:

1. Django session auth (login olmuş brauzer)
2. Token auth

Header formatı:

```http
Authorization: Token <token_value>
```

Token yaratmaq:

```bash
python3 manage.py drf_create_token <username>
```

Auth yoxdursa GraphQL cavabı (`401`) bu formadadır:

```json
{
  "errors": [
    { "message": "Bu emeliyyat ucun daxil olmaq teleb olunur." }
  ]
}
```

## 3. Sorğu formatı

Body formatı:

```json
{
  "query": "query { health { version framework } }",
  "variables": {}
}
```

`variables` optional-dır.

## 4. Query-lər

## 4.1 `health`

```graphql
query Health {
  health {
    version
    framework
  }
}
```

## 4.2 `capabilities`

Frontend üçün istifadəçi rolunu və icazə matrisini qaytarır.

```graphql
query Capabilities {
  capabilities {
    roles { isAdmin isOperator isStudent }
    apiPermissions { key label allowed }
    webSections { key label allowed }
  }
}
```

## 4.3 `products(q, limit, offset)`

- `limit` default: `50`
- `limit` max: `200`
- `offset` default: `0`

```graphql
query Products($q: String!, $limit: Int!, $offset: Int!) {
  products(q: $q, limit: $limit, offset: $offset) {
    meta { version framework total limit offset }
    items {
      id
      sku
      name
      unit
      stockOnHand
      inUse
      defect
      registeredTotal
    }
  }
}
```

Variables:

```json
{
  "q": "GQL",
  "limit": 10,
  "offset": 0
}
```

## 4.4 `product(id)`

```graphql
query Product($id: Int!) {
  product(id: $id) {
    meta { version framework }
    item {
      id
      sku
      name
      balances { location quantity }
      assignments { team quantity status }
    }
  }
}
```

## 4.5 `teams(q, limit, offset)`

```graphql
query Teams {
  teams(limit: 10, offset: 0) {
    meta { total limit offset }
    items { id name category isActive scorePercent }
  }
}
```

## 4.6 `handoverAssignments(status, teamId, limit, offset)`

`status` dəyərləri: `ALL`, `ACTIVE`, `PARTIAL`, `RETURNED`, `DAMAGED`

```graphql
query HandoverAssignments {
  handoverAssignments(status: "ACTIVE", limit: 10, offset: 0) {
    meta { total }
    items {
      id
      teamId
      teamName
      productId
      productName
      quantity
      status
      assignedAt
      returnedAt
    }
  }
}
```

## 4.7 `notifications(unreadOnly, limit, offset)`

```graphql
query Notifications {
  notifications(unreadOnly: true, limit: 10, offset: 0) {
    meta { total }
    items { id message level isRead createdAt }
  }
}
```

## 4.8 `apiRequestLogs(...)`

Filtrlər:
- `requestId`
- `framework` (`rest|drf|graphql`)
- `endpoint`
- `statusCode`
- `createdFrom` / `createdTo` (ISO-8601 və ya `YYYY-MM-DD`)
- `order` (`asc|desc`)
- `limit`, `offset`

```graphql
query ApiRequestLogs {
  apiRequestLogs(framework: "graphql", order: "desc", limit: 10, offset: 0) {
    meta { total limit offset }
    items {
      id
      framework
      endpoint
      method
      requestId
      statusCode
      durationMs
      ipAddress
      username
      createdAt
    }
  }
}
```

## 4.9 `teamRequests(status, mineOnly, limit, offset)`

Komanda sorğularının siyahısı.

- Admin: bütün sorğuları görə bilir (`mineOnly: true` olsa yalnız öz sorğuları)
- Digər rollar: yalnız öz sorğularını görür
- `status`: `ALL | PENDING | APPROVED | REJECTED`

```graphql
query TeamRequests {
  teamRequests(status: "PENDING", limit: 20, offset: 0) {
    meta { total limit offset }
    items {
      id
      name
      startupNames
      studentNames
      status
      requestedBy
      approvedTeamId
      approvedTeamName
      createdAt
    }
  }
}
```

## 5. Mutation-lar

## 5.1 `createTeamRequest(input)` (Tövsiyə olunan frontend axını)

Frontend komanda sorğusunu yaradır, amma bu mərhələdə real `Team` yaradılmır.
Sorğu `pending` statusunda saxlanır və admin təsdiqini gözləyir.

```graphql
mutation CreateTeamRequest($input: TeamRequestCreateInput!) {
  createTeamRequest(input: $input) {
    ok
    httpStatus
    item {
      id
      name
      startupNames
      studentNames
      status
      requestedBy
    }
    error { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "name": "Koliyyy",
    "startupNames": "Tesy",
    "studentNames": ["Qədim", "Nərgiz"]
  }
}
```

## 5.2 `reviewTeamRequest(input)` (Admin)

Admin sorğunu `APPROVE` və ya `REJECT` edir.

- `APPROVE`: bu anda real `Team` və tələbə bağları yaradılır.
- `REJECT`: sorğu rədd olunur, data əsas cədvəllərə yazılmır.

```graphql
mutation ReviewTeamRequest($input: TeamRequestReviewInput!) {
  reviewTeamRequest(input: $input) {
    ok
    httpStatus
    item {
      id
      status
      approvedTeamId
      approvedTeamName
      reviewNote
      reviewedBy
      reviewedAt
    }
    error { code message }
  }
}
```

Variables (`APPROVE`):

```json
{
  "input": {
    "requestId": 12,
    "decision": "APPROVE"
  }
}
```

## 5.3 `createTeam(input)` (Admin, birbaşa yaratma)

Yeni komanda yaradır və daxil edilən tələbələri həmin komandaya bağlayır.

İcazə: `Admin` (hazırkı contract-da `api.teams.write` daxili admin icazəsi ilə qorunur).

```graphql
mutation CreateTeam($input: TeamCreateInput!) {
  createTeam(input: $input) {
    ok
    httpStatus
    item {
      id
      name
      startupNames
      description
      studentNames
    }
    error { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "name": "Koliyyy",
    "startupNames": "Tesy",
    "studentNames": ["Qədim", "Nərgiz"]
  }
}
```

Uğurlu cavab (`201`) nümunəsi:

```json
{
  "data": {
    "createTeam": {
      "ok": true,
      "httpStatus": 201,
      "item": {
        "id": 15,
        "name": "Koliyyy",
        "startupNames": "Tesy",
        "description": "",
        "studentNames": ["Qədim", "Nərgiz"]
      },
      "error": null
    }
  }
}
```

## 5.4 `createMovement(input)`

Idempotent mutation-dır. `requestId` eyni payload ilə təkrar gələrsə dublikat movement yaranmır.

```graphql
mutation CreateMovement($input: MovementCreateInput!) {
  createMovement(input: $input) {
    ok
    httpStatus
    meta { requestId version framework }
    item {
      movementId
      productId
      location
      movementType
      quantity
      balanceAfter
      createdAt
    }
    error { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "requestId": "gql-move-001",
    "productId": 1,
    "location": "Əsas Anbar",
    "movementType": "OUT",
    "quantity": "2",
    "note": "API test"
  }
}
```

`movementType` dəyərləri: `IN`, `OUT`, `ADJUST`, `DEFECT`, `DEFECT_RETURN`

## 5.5 `markNotificationsRead(input)`

- `ids` verilsə yalnız həmin notification-lar `read` olur.
- `ids` verilməsə bütün unread notification-lar `read` olur.

```graphql
mutation MarkRead($input: NotificationsMarkReadInput!) {
  markNotificationsRead(input: $input) {
    ok
    httpStatus
    count
    error { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "ids": [1, 2, 3]
  }
}
```

## 5.6 `handoverReturn(input)`

```graphql
mutation HandoverReturn($input: HandoverReturnInput!) {
  handoverReturn(input: $input) {
    ok
    httpStatus
    item {
      assignmentId
      status
      quantity
      returnedQty
      returnedAt
    }
    error { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "assignmentId": 12,
    "returnQty": "1"
  }
}
```

## 5.7 `createHandover(input)`

Komandaya toplu təhvil yaratmaq üçündür.

```graphql
mutation CreateHandover($input: HandoverCreateInput!) {
  createHandover(input: $input) {
    ok
    httpStatus
    items {
      assignmentId
      teamId
      teamName
      productId
      productName
      quantity
      status
    }
    error { code message }
  }
}
```

Variables:

```json
{
  "input": {
    "teamId": 3,
    "requestId": "handover-req-001",
    "location": "Əsas Anbar",
    "note": "Batch handover",
    "items": [
      { "productId": 1, "quantity": "2", "note": "Laptop" },
      { "productId": 2, "quantity": "1", "note": "Router" }
    ]
  }
}
```

## 6. Error contract

GraphQL-də 2 error kanalı var:

1. Transport/query error (`errors[]`):

```json
{
  "errors": [
    { "message": "Bu emeliyyat ucun icaze yoxdur." }
  ],
  "data": null
}
```

2. Mutation business error (`data.<mutation>.error`):

```json
{
  "data": {
    "createMovement": {
      "ok": false,
      "httpStatus": 409,
      "error": {
        "code": "idempotency_conflict",
        "message": "Bu request_id başqa payload ilə artıq istifadə olunub."
      }
    }
  }
}
```

## 7. Tez test üçün nümunələr

Serveri qaldır:

```bash
python3 manage.py runserver
```

GraphiQL (yalnız `DEBUG=True`):

```text
http://127.0.0.1:7777/api/v1/graphql/
```

Token ilə `curl` query:

```bash
curl -X POST http://127.0.0.1:7777/api/v1/graphql/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Token <token_value>" \
  -d '{"query":"query { health { version framework } }"}'
```

Token ilə `curl` mutation:

```bash
curl -X POST http://127.0.0.1:7777/api/v1/graphql/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Token <token_value>" \
  -d '{"query":"mutation($input: MovementCreateInput!){ createMovement(input:$input){ ok httpStatus error{code message} item{movementId balanceAfter} } }","variables":{"input":{"requestId":"curl-req-1","productId":1,"location":"Əsas Anbar","movementType":"OUT","quantity":"1"}}}'
```

## 8. Frontend üçün vacib qeydlər

- Decimal dəyərlər string kimi qaytarılır (`"3.000"`).
- Pagination `limit/offset` ilə işləyir.
- Menyu və action-ları `capabilities` query nəticəsinə görə render et.
- Retry mexanizmi üçün mutation-larda `requestId` göndərmək tövsiyə olunur.
- Community forum list item-larında `can_delete` sahəsinə baxıb post sil düyməsini yalnız icazəli istifadəçiyə göstər.
- Community students list item-larında `is_online` sahəsi heartbeat TTL pəncərəsinə əsaslanan canlı statusdur.

## 9. Community REST əlavələri (GraphQL ilə paralel)

### 9.1 Online heartbeat

```bash
curl -X POST http://127.0.0.1:7777/api/v1/community/presence/heartbeat/ \
  -H "Authorization: Token <token_value>" \
  -H "Accept: application/json"
```

### 9.2 Forum post silmə

```bash
curl -X DELETE http://127.0.0.1:7777/api/v1/community/forum-posts/44/ \
  -H "Authorization: Token <token_value>" \
  -H "Accept: application/json"
```
