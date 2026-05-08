# Project Structure (Canonical)

Son yenilənmə: 2026-04-21

## Aktiv qovluqlar
- `backend/` — əsas Django backend və Matrix core chat UI.
- `docs/` — əməliyyat, audit və refactor sənədləri.
- `scripts/` — backend-only fullstack start/smoke skriptləri.

## Aktiv işə salma
- Backend dev: `cd backend && python3 manage.py runserver 0.0.0.0:7777`
- Backend + infra: `./scripts/start_fullstack.sh`
- Backend smoke: `./scripts/full_stack_smoke.sh`

## Qısa qeyd
- Root səviyyədə `frontend/` artıq canonical modul deyil.
- Telegram runtime sökülüb; tarixi istinadlar `history.md` daxilində saxlanılır.
- Matrix yalnız core chat contract ilə işləyir: workspace list/create/join/leave/close, room messages, members, moderation.
