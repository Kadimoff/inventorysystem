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

`seed_qa_audit` resets the QA account passwords, so it guards itself: it runs only
when `DEBUG=True`, or when `--allow-non-debug` is passed explicitly. Before writing it
prints the target database (`NAME`/`HOST`/`PORT`, never the password). With
`DEBUG=False` and no flag it stops with a `CommandError`.
`scripts/run_qa_audit.sh` runs with the default `DEBUG=True`, so it needs no flag.

```bash
python manage.py seed_qa_audit                      # DEBUG=True (local/QA)
python manage.py seed_qa_audit --allow-non-debug    # DEBUG=False, disposable QA DB only
```
