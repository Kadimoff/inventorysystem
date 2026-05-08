# Matrix Chat Arxitekturası

## 1) Fluffy mexanizmindən çıxarılan iş prinsipi

Fluffy qatından götürülən əsas ideyalar:

- Session-first axın: əvvəl kimlik, sonra otaqlar və mesajlar.
- Room-centric model: bütün əməliyyatlar `room_id` ətrafında qurulur.
- Incremental sync: `next_batch/since` token ilə unread və dəyişikliklərin periodik yenilənməsi.
- Optimistic compose: mesaj lokalda dərhal görünür, backend cavabına görə təsdiqlənir.
- Feature layering: əsas chat + kanal/workspace + call/voice kimi modulların ayrılması.

Bu prinsiplər saxlanılıb, amma xarici frontend asılılığı çıxarılıb.

## 2) Yeni sistem (Matrix-native)

### UI Layer

- Səhifə: `backend/warehouse/templates/warehouse/matrix_messages.html`
- Modul blokları:
  - Session idarəetməsi
  - Otaq siyahısı + filter + pin
  - Mesaj axını + composer
  - Workspace/Kanal idarəetməsi
  - Mentor call və voice chat

### Auth Layer

- Public giriş paneli: `/backend-guide/`
- Endpoint-lər:
  - `POST /api/v1/public/quick-register/`
  - `POST /api/v1/public/login/`
- Login olduqdan sonra birbaşa `/messages/`.

### Matrix API Layer

- Session:
  - `GET /api/v1/matrix/session/?ensure=0`
  - `POST /api/v1/matrix/bootstrap/`
- Rooms:
  - `GET /api/v1/matrix/rooms/`
  - `POST /api/v1/matrix/rooms/create/`
  - `POST /api/v1/matrix/rooms/join/`
- Messages:
  - `GET /api/v1/matrix/rooms/<room_id>/messages/`
  - `POST /api/v1/matrix/rooms/<room_id>/messages/`
  - `POST /api/v1/matrix/rooms/<room_id>/read/`
- Sync:
  - `GET /api/v1/matrix/sync/?since=...`
- Workspace/kanal:
  - `GET/POST /api/v1/matrix/workspaces/`
  - `POST /api/v1/matrix/workspaces/<id>/join/`
  - `POST /api/v1/matrix/workspaces/<id>/close/`
- Voice/call:
  - `GET/POST /api/v1/matrix/rooms/<room_id>/voice/`
  - `POST /api/v1/matrix/rooms/<room_id>/voice/join/`
  - `POST /api/v1/matrix/rooms/<room_id>/voice/stop/`

### Service Layer

- `warehouse/matrix_synapse.py`
- Service-session rejimi (`MATRIX_SERVICE_ACCESS_TOKEN`, `MATRIX_SERVICE_USER_ID`) aktiv olduqda user-başına login yükü azalır.

## 3) Data/State axını

1. User login olur.
2. `matrix/bootstrap` və ya `matrix/session` ilə session status alınır.
3. `matrix/rooms` ilə otaqlar çəkilir.
4. Aktiv otaq üçün `rooms/<id>/messages` çağırılır.
5. Fon-da `matrix/sync` 15 saniyə intervalı ilə unread və yeni event-ləri yeniləyir.
6. Mesaj göndərişində optimistic UI, sonra server təsdiqi.

## 4) Niyə bu model daha uyğundur

- Xarici frontend vendor asılılığı yoxdur.
- Auth və access control tam backend qaydaları ilə idarə olunur.
- Debug/log və endpoint davranışı vahid sistemdə izlənir.
- Gələcək custom UI inkişafı (role-based panel, mentor workspace UX, audit) daha rahatdır.
