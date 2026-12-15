# Functional QA audit

Latest report: [FUNCTIONAL_AUDIT_2026-07-14.md](FUNCTIONAL_AUDIT_2026-07-14.md)

The audit suite runs against a disposable PostgreSQL database whose name must
contain `qa`. It never reuses the normal inventory database.

```bash
./scripts/run_qa_audit.sh
```

Optional real Gmail acceptance test:

```bash
QA_RUN_GMAIL=1 QA_GMAIL_RECIPIENT="recipient@example.com" ./scripts/run_qa_audit.sh
```

Browser evidence is written under `frontend/qa-artifacts/` and is ignored by
Git. The deterministic fixtures are created by `python manage.py seed_qa_audit`.
Default fixture credentials are test-only and must never be used outside a QA
database.
