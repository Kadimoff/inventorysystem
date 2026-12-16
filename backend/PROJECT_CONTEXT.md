# Project Context (Inventory System)

## Stack
- Django 4.2 (Python 3.12)
- PostgreSQL database (the only supported engine; SQLite is not supported)
- Operator panel: server-rendered Django templates
- Student portal: a separate Next.js app in `../frontend/`, talking only to `/api/v2/` (JWT access token + refresh cookie)
- Static assets in `static/`, uploads in `media/`

## Core Apps & Folders
- `warehouse/`: main business logic (models, views, forms, services)
- `config/`: Django project settings + URLs
- `templates/base.html`: global layout + CSS
- `warehouse/templates/warehouse/`: page templates for each module

## Key Domain Models
- Inventory: `Product`, `InventoryBalance`, `StockMovement`
- Teams: `Team`, `TeamCategory`
- Students: `Student`, `StudentRole`, `StudentSkill`
- Ideas/Projects: `Idea`
- Handover: `DeviceAssignment`

## Main Flows
- **Handover create** (`/handover/`): creates `DeviceAssignment` and writes a stock OUT movement.
- **Return** (`/handover/<id>/return/`): asks for quantity; IN movement is created; status becomes `PARTIAL` or `RETURNED`.
- **Consistency check**: available in `Settings` page via `check_inventory_consistency()`.

## UI/UX Conventions
- Global styles in `templates/base.html` (cards, buttons, layout).
- Compact numeric formatting:
  - Quantities: `qty_compact` for display, `qty_full` for tooltips.
  - Currency: `azn_compact` for display, `azn_full` for tooltips.
- Handover list uses `+/-` signs for quantities and a modal for return quantity.
- Team page has category color chips and active/inactive filters.

## Recent Behaviors
- Handover team selection persists via `localStorage` and auto-filters the list.
- Student roles can be created inline with `+` from the student form.
- Team cards show student chips with role label under the name.

## Where to Change What
- Data/logic: `warehouse/views.py`, `warehouse/services.py`, `warehouse/models.py`
- Portal API: `warehouse/api_v2.py` (+ `api_v2_urls.py`, `api_errors.py`)
- Review flows: `warehouse/registrations.py`, `warehouse/student_applications.py`
- Portal UI: `../frontend/src/` (design contract: `../frontend/DESIGN.md`)
- Forms: `warehouse/forms.py`
- UI: `warehouse/templates/warehouse/*.html`
- Global layout and styles: `templates/base.html`

## Safety Notes
- Avoid editing `media/`, `logs/`, `tmp_imports/` unless explicitly requested.
- Prefer small, targeted changes.
