# Matrix-Native Chat Frontend Setup

Bu sənəd ASOIU Community üçün Matrix backend-ə birbaşa qoşulan daxili frontend quruluşunu izah edir.

## Aktiv frontend

- UI yol: `/messages/`
- Template: `backend/warehouse/templates/warehouse/matrix_messages.html`
- Auth panel: `/backend-guide/`

## İş prinsipi

- User Django session ilə daxil olur.
- Frontend birbaşa backend Matrix endpoint-lərinə qoşulur.
- Otaqlar, mesaj axını, unread sync, workspace/mentor-call və voice funksiyaları eyni UI daxilində işləyir.

## Fullstack start

```bash
cp .env.fullstack.example .env.fullstack
./scripts/start_fullstack.sh
```

## Lazım olan env-lər

- `MATRIX_ENABLED=1`
- `MATRIX_BASE_URL=http://synapse:8008` (docker daxilində)
- `MATRIX_SERVER_NAME=localhost`
- `MATRIX_SHARED_SECRET=...`
- `MATRIX_PASSWORD_PEPPER=...`
- `MATRIX_SERVICE_ACCESS_TOKEN=...` (tövsiyə olunur)
- `MATRIX_SERVICE_USER_ID=@svc_matrix:localhost` (tövsiyə olunur)

## URL-lər

- Backend: `http://127.0.0.1:7777`
- Chat UI: `http://127.0.0.1:7777/messages/`
- Auth panel: `http://127.0.0.1:7777/backend-guide/`
- Synapse: `http://127.0.0.1:8008`

## Qeyd

- Xarici chat frontend qatından asılılıq çıxarılıb.
- Sistem Matrix-native rejimdə yalnız backend endpoint-ləri ilə işləyir.
