# Chat Log Analysis (High Level)

Tarix: 2026-02-24

## Əsas simptomlar

- `POST /api/v1/matrix/bootstrap/` -> `502 Bad Gateway`
- `POST /api/v1/matrix/rooms/create/` -> `502 Bad Gateway`
- `POST /api/v1/matrix/workspaces/` -> `502 Bad Gateway`
- `GET /api/v1/matrix/sync/` və `GET /api/v1/matrix/session/?ensure=0` çox vaxt `200`

## Root cause

1. **Matrix login rate-limit (429)**
   - User-başına login cəhdləri çoxaldıqda Synapse `429` qaytarırdı.
   - Bu da backenddə `MatrixUnavailableError` -> `502` kimi görünürdü.

2. **Session yoxlama və bootstrap davranış fərqi**
   - `ensure=0` yalnız cache yoxlayır, real login/session yaratmır.
   - UI tərəfində bu bəzən “session var” kimi anlaşılırdı.

3. **Kanal görünməsi (discoverability)**
   - Public kanal yaradılsa da digər user həmin otağa qoşulmadıqda listdə görünmürdü.

## Tətbiq olunan düzəlişlər

- `matrix_session?ensure=0` login etmədən yalnız cache check edir.
- Login `429` zamanı cooldown tətbiq olundu (flood azalır).
- Token alma axınında lazımsız ikinci force-login cəhdi çıxarıldı.
- Public workspace kanalları üçün `matrix_rooms` yüklənəndə auto-join tətbiq edildi.
- **Service session mode** əlavə olundu:
  - `MATRIX_SERVICE_ACCESS_TOKEN`
  - `MATRIX_SERVICE_USER_ID`
  - Matrix əməliyyatları user-başına login əvəzinə service account ilə icra olunur.

## Cari risklər

- Synapse down olarsa bütün chat funksiyaları dayanacaq (single point).
- Service token expiry/revoke olarsa chat əməliyyatları yenə 502 verə bilər.

## Tövsiyə olunan monitorinq

- Endpoint health:
  - `/api/v1/matrix/session/`
  - `/api/v1/matrix/rooms/`
  - `/api/v1/matrix/rooms/<id>/messages/`
- Alert qaydası:
  - 5 dəqiqədə `matrix_*` endpoint-lərdə `5xx > 5%`
- Synapse check:
  - `/_matrix/client/versions`
  - `/_synapse/admin/v1/register` (nonce check)
