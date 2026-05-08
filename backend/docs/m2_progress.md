# M2 Progress (Implemented)

## Core Backend
- `StockMovement` expanded with:
  - `DEFECT`
  - `DEFECT_RETURN`
- `DeviceAssignment` expanded with `status`:
  - `active`, `returned`, `partial`, `damaged`
- Existing records migration:
  - if `returned_at` is set -> `status=returned`

## Behavior Changes
- Defect operations now use explicit movement type, not only note parsing.
- Defect restore uses `DEFECT_RETURN`.
- Assignment "in-use" calculations now use assignment `status` (`active`, `partial`).
- Return flow updates stock + assignment status atomically.

## UI/UX Improvements
- Dashboard:
  - New command-center section with operational KPIs.
  - Recent movement quantities shown as + / - pills.
  - Defect-tag in movement history.
- Products:
  - Cleaner table interactions (sticky header, row hover).
  - Added `Vəziyyəti` column (Normal / Diqqət! / Stok bitdi).
  - Team display chip.
  - Defect cards styled as warning blocks.
