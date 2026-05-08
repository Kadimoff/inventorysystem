# Project Instructions for Codex

## Goals
- Preserve the current behavior and structure of the project.
- Make only the minimal changes required to complete a request.

## Project Context
- This is a Django 4.2 project with a single core app: `warehouse`.
- Database is PostgreSQL and file uploads live in `media/`.
- UI is server-rendered with Django templates under `templates/` and `warehouse/templates/`.
- Before coding, always read `CODEX_HANDOFF.md` first, then `PROJECT_CONTEXT.md`.
- At the end of every session, add/update a short session note in `CODEX_HANDOFF.md` describing what changed.

## Change Safety
- Avoid refactors, formatting-only changes, or dependency updates unless explicitly asked.
- Do not modify existing data files (e.g., `media/`, `logs/`, `tmp_imports/`) unless the user asks.
- If a request risks altering behavior, ask for confirmation before proceeding.

## Workflow
- Prefer small, targeted edits.
- Run tests only if requested or necessary to validate a change.
- Clearly summarize any changes made and which files were touched.
