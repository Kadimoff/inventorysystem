# Project Structure

Son yenilənmə: 2026-12-16

- `backend/` — Django inventory sistemi, server-rendered idarəetmə paneli və portal üçün `/api/v2/` REST API.
- `backend/warehouse/` — inventory, handover, team/student, supplier/purchase, CMS, program/survey və audit modulları.
- `frontend/` — tələbə portalı və public sayt (Next.js 16, React 19, plain CSS). Backend-ə yalnız `/api/v2/` ilə qoşulur. Dizayn müqaviləsi: `frontend/DESIGN.md`. E2E: `frontend/e2e/`.
- `docs/` — API bələdçisi (`docs/STUDENT_PORTAL_API_V2.md`), QA auditi, planlar.
- `scripts/` — lokal start və smoke yoxlamaları.
- `docker-compose.fullstack.yml` — PostgreSQL, Redis, Django backend və Next.js frontend.
- `history.md` — yalnız tarixi dəyişiklik qeydləri.

Aktiv sistemdə ayrıca sosial şəbəkə və mesajlaşma serveri yoxdur. REST v1, DRF v1 səthləri və GraphQL 2026-12-16-da silinib; yeganə API `/api/v2/`-dir.
