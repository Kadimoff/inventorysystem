# Project Structure

Son yenilənmə: 2026-07-14

- `backend/` — Django inventory sistemi, server-rendered idarəetmə paneli və portal üçün `/api/v2/` REST API.
- `backend/warehouse/` — inventory, handover, team/student, supplier/purchase, CMS, program/survey və audit modulları.
- `scripts/` — lokal start və smoke yoxlamaları.
- `docker-compose.fullstack.yml` — PostgreSQL, Redis və Django backend.
- `history.md` — yalnız tarixi dəyişiklik qeydləri.

Aktiv sistemdə ayrıca sosial şəbəkə, mesajlaşma serveri və frontend runtime yoxdur.
