# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Django 4.2 inventory management system serving as the **backend API** for the Student Startup Community frontend integration. The system manages multi-location inventory, team/student records, equipment handovers, community features, and Matrix chat — exposed via a REST API v1 and a Strawberry GraphQL API.

**Student Startup Community Integration Goal:** The Student Startup Community frontend consumes this system's REST API (`/api/v1/`) and GraphQL endpoint (`/api/v1/graphql/`). CORS and token-based auth are the primary integration points.

---

## Development Commands

All commands run from `backend/`:

```bash
# Setup
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 manage.py migrate
python3 manage.py createsuperuser

# Dev server (port 7777)
python3 manage.py runserver 0.0.0.0:7777

# Tests
python3 manage.py test warehouse.tests        # all tests
python3 manage.py test warehouse.tests.test_api_v1  # single file
python3 manage.py ci_smoke                    # smoke test suite

# Fullstack with Docker (from repo root)
./scripts/start_fullstack.sh
docker compose -f docker-compose.fullstack.yml up -d

# Production
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

### Useful management commands

```bash
python3 manage.py export_graphql_schema       # → docs/graphql/schema.graphql
python3 manage.py drf_create_token <username> # API token for testing
python3 manage.py health_slo_gate --iterations 5
python3 manage.py release_readiness --target prod --require-redis
python3 manage.py cleanup_api_request_logs --days 30
python3 manage.py enforce_token_lifecycle --dry-run --max-age-days 180
```

---

## Architecture

```
backend/
├── config/          # Django settings, root URLs, WSGI/ASGI
└── warehouse/       # Single Django app — all domain logic lives here
    ├── models.py         # 47 model classes (~1500 lines)
    ├── api_v1.py         # REST API v1 (~6300 lines, 100+ endpoints)
    ├── graphql/          # Strawberry GraphQL
    │   ├── schema.py     # Types, queries, mutations (~45KB)
    │   └── views.py
    ├── views.py          # Server-rendered web UI (~4600 lines)
    ├── services.py       # Core inventory business logic
    ├── api_services.py   # API helper functions
    ├── permissions.py    # Role-based access control
    ├── matrix_synapse.py # Matrix/Synapse chat bridge (~800 lines)
    ├── forms.py          # Django forms
    ├── urls.py           # URL routing
    └── tests/            # 36 test files (test_*.py)
```

### Layering rules

- `api_v1.py` and `graphql/schema.py` are the public surface — they call `services.py` and `api_services.py`, never raw ORM except for simple reads.
- `services.py` owns all writes that touch `InventoryBalance` or `StockMovement` — always uses `select_for_update()` inside an atomic transaction.
- `permissions.py` wraps all authorization — consult it before adding new endpoints. Permission rules are DB-driven (`RolePermissionRule` model).
- Matrix integration is fully encapsulated in `matrix_synapse.py`; the flag `MATRIX_ENABLED` (env) gates all Synapse calls.

### Key domain models

| Group | Models |
|---|---|
| Inventory | `Product`, `Category`, `Location`, `InventoryBalance`, `StockMovement` |
| People | `Student`, `Team`, `TeamCategory`, `StudentRole`, `Skill`, `StudentSkill` |
| Workflow | `ProductRequest`, `ProductRequestItem`, `RegistrationRequest`, `TeamRequest`, `DeviceAssignment` |
| Community | `CommunityPost`, `CommunityChannel`, `CommunityDirectMessage` |
| Matrix Chat | `MatrixWorkspaceRoom`, `MatrixWorkspaceMembership`, `MatrixDirectConversation` |
| Auth | `LoginOtpChallenge`, `RegistrationOtpChallenge`, `RolePermissionRule`, `ApiIdempotencyKey` |
| Observability | `ApiRequestLog`, `AuditLog`, `Notification` |

---

## API — Student Startup Community Integration Reference

### Authentication

Two modes, both supported by the frontend:

1. **Token auth** (preferred for SPA/Student Startup Community): `Authorization: Token <token>`
2. **Session auth**: Django session cookie (web UI only)

OTP login flow for new users:
```
POST /api/v1/login/otp/request  → POST /api/v1/login/otp/verify  → token returned
```

Bootstrap endpoint (call once after login to get all permissions and nav links):
```
GET /api/v1/
```

### CORS / Environment

For Student Startup Community to call the API, set in `.env.local` or `.env.production`:
```
API_CORS_ALLOWED_ORIGINS=http://localhost:3000,https://yenihub.example.com
API_CORS_ALLOW_CREDENTIALS=1
DJANGO_CSRF_TRUSTED_ORIGINS=https://yenihub.example.com
```

### Key REST endpoints

```
GET  /api/v1/health                          # Health check (no auth)
GET  /api/v1/                                # Bootstrap: user + roles + links

# Products & Inventory
GET  /api/v1/products/
GET  /api/v1/product/<id>/
POST /api/v1/create-movement/

# Teams & Students
GET  /api/v1/community/students/
GET  /api/v1/community/teams/
GET  /api/v1/community/profiles/me
GET  /api/v1/community/profiles/

# News & CMS
GET  /api/v1/news-feed/
GET  /api/v1/home-spotlight/

# Matrix Chat
GET  /api/v1/matrix/session/
POST /api/v1/matrix/bootstrap/
GET  /api/v1/matrix/rooms/
GET  /api/v1/matrix/rooms/<id>/messages/
POST /api/v1/matrix/rooms/<id>/messages/
GET  /api/v1/matrix/workspaces/
POST /api/v1/matrix/workspaces/<id>/join/
```

### GraphQL endpoint

`POST /api/v1/graphql/`

Run `python3 manage.py export_graphql_schema` to get the full typed schema at `docs/graphql/schema.graphql`. The schema covers products, movements, teams, handovers, notifications, and API logs.

Idempotency: mutations accept a `requestId` argument — pass a UUID from the frontend to make mutations safe to retry.

### Rate limiting

Default: 120 req/min per user/IP. Response headers: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After`.

---

## Environment Variables

Copy `.env.local.example` → `.env.local` for local dev. Key variables:

```bash
DATABASE_URL=postgresql://user:pass@localhost/dbname
REDIS_URL=redis://127.0.0.1:6379/1
EMAIL_HOST / EMAIL_HOST_USER / EMAIL_HOST_PASSWORD   # OTP emails
MATRIX_ENABLED=0          # Set 1 to enable Synapse chat
API_CORS_ALLOWED_ORIGINS=http://localhost:3000
DJANGO_DEBUG=1
```

Full variable reference: `backend/.env.local.example` and `backend/.env.production.example`.

---

## Testing

Tests live in `backend/warehouse/tests/`. File naming mirrors the feature:

- `test_api_v1.py` — core REST endpoints
- `test_graphql_api_v1.py` — GraphQL queries and mutations
- `test_public_registration_api.py` — OTP registration flow
- `test_api_community.py` — profiles, forum, mentions
- `test_role_permissions_matrix.py` — RBAC
- `test_importers.py` — bulk Excel/CSV import

Each test file is self-contained with its own fixtures. Run a specific file:
```bash
python3 manage.py test warehouse.tests.test_graphql_api_v1
```

---

## Student Startup Community Frontend — Design & UX Guidelines

Frontend SPA lives at `yeni-hub./yeni-hub/frontend/` (index.html, app.js, styles.css).

### Language
All user-facing text is in **Azerbaijani**. Do not use English for UI labels, buttons, headings, or placeholders.

### Auth modal rules
- **Login mode**: show username/password fields only. Do not show demo account shortcuts or passwords in the UI.
- **Register mode**: show **only 3 fields** — username, name (optional), password. No advanced fields (title, company, industry, skills, about). Placeholders must be simple and realistic: `musa_aliyev`, `Musa Aliyev`, `ən azı 8 simvol`.
### Landing page structure
1. **Hero** — eyebrow + h1 + description + CTA buttons + hero-proof metrics + mock-window visual
2. **Features** (`.landing-features`) — centered heading + 4-column `.feature-row` with `.feature-item` (icon box + text)
3. **Communities** (`.landing-communities`) — soft background section, heading + description left, "Bütün icmalara bax" button right, `.community-strip` grid below
4. **Community members** (`.demo-personas-section`) — animated member profile slider with avatar, name, title, skill tags, and profile preview action
5. **Footer** — Student Startup Community brand + Haqqında / Gizlilik / Karyera / Yardım

### API routing (Docker)
- `API_BASE = "/api/v1/yh"` — all API calls use this prefix, proxied by nginx to `backend:7777`
- `absoluteUrl()` skips API_BASE for `/media/` and `/static/` paths (served directly by nginx → backend)
- Never change `API_BASE` to a full `http://` URL — this breaks the nginx proxy setup

### Color / design tokens
- Primary green: `--green-500` (#22c55e), dark: `--green-700` (#15803d)
- Page background: `--page` (#f5f8f5 light, #07110b dark)
- Panel: `--panel` (white / #111a15), panel-soft: `--panel-soft`
- Text: `--ink`, muted: `--muted`, borders: `--line`
- Border-radius: `--radius-lg` (24px), `--radius-md` (18px), `--radius-sm` (14px)

---

## Important Documentation

- `backend/README.md` — full backend reference
- `backend/CODEX_HANDOFF.md` — detailed architecture and design decisions (71KB)
- `backend/PROJECT_CONTEXT.md` — architecture rationale
- `backend/DEPLOYMENT.md` — production deploy procedures
- `FULL_STACK_RUNBOOK.md` — Docker fullstack startup guide
- `docs/graphql/schema.graphql` — generated GraphQL schema (run export command above)
