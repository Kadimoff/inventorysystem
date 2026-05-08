# Full Stack Runbook (Backend Core)

Son yenilənmə: 2026-04-21

## 1) İlk quraşdırma

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 manage.py migrate
```

## 2) Local env

- Backend: `backend/.env.local`
- Root docker env: `.env.fullstack`

Minimal backend `.env.local` nümunəsi:

```env
DATABASE_URL=postgresql://inventory:inventory@127.0.0.1:5432/inventory
REDIS_URL=redis://127.0.0.1:6379/1
MATRIX_ENABLED=1
MATRIX_BASE_URL=http://127.0.0.1:8008
MATRIX_SERVER_NAME=localhost
MATRIX_SHARED_SECRET=replace-me
MATRIX_PASSWORD_PEPPER=replace-me
```

## 3) Dev server

```bash
cd backend
source .venv/bin/activate
python3 manage.py runserver 0.0.0.0:7777
```

Chat UI:
- Auth guide: `http://127.0.0.1:7777/backend-guide/`
- Matrix core chat: `http://127.0.0.1:7777/messages/`

## 4) Smoke

```bash
./scripts/full_stack_smoke.sh
```

Sürətli variant:

```bash
./scripts/full_stack_smoke.sh --skip-backend-tests
```

## 5) Docker ilə backend stack

```bash
cp .env.fullstack.example .env.fullstack
./scripts/start_fullstack.sh
```

Servislər:
- Backend: `http://127.0.0.1:7777`
- Synapse (Matrix aktivdirsə): `http://127.0.0.1:8008`

Stop:

```bash
docker compose -f docker-compose.fullstack.yml --env-file .env.fullstack down
```

## 6) Matrix core contract

Saxlanılan endpoint-lər:
- `GET /api/v1/matrix/session/`
- `POST /api/v1/matrix/bootstrap/`
- `GET /api/v1/matrix/rooms/`
- `GET|POST /api/v1/matrix/rooms/<room_id>/messages/`
- `GET /api/v1/matrix/rooms/<room_id>/members/`
- `POST /api/v1/matrix/rooms/<room_id>/moderation/kick/`
- `POST /api/v1/matrix/rooms/<room_id>/moderation/ban/`
- `POST /api/v1/matrix/rooms/<room_id>/moderation/unban/`
- `GET|POST /api/v1/matrix/workspaces/`
- `POST /api/v1/matrix/workspaces/<workspace_id>/join/`
- `POST /api/v1/matrix/workspaces/<workspace_id>/leave/`
- `POST /api/v1/matrix/workspaces/<workspace_id>/close/`
- `GET /api/v1/matrix/workspaces/archived/`

Prinsiplər:
- Room list endpoint read-only-dir və auto-join etmir.
- Join yalnız explicit endpoint ilə edilir.
- Private workspace join üçün shared code hash ilə yoxlanılır.
- Plain text room code saxlanmır və response-larda qaytarılmır.
- Message/members axını local membership olmadan açılmır.

## 7) Tarix

- Köhnə Telegram və frontend rollout qeydləri yalnız `history.md` daxilində saxlanılır.
