---
paths: ["ingestion/**", "jobs/**", "intelligence/**"]
---
- Fetch external data before opening the persistence transaction; repositories `flush()`, services own `commit()`.
- Acquisition must not depend on AI enrichment. Normalize identifiers and UTC datetimes at boundaries; unknown stays NULL.
- Tests: mock HTTP, cover idempotent replay, rollback and failed run status. No real API calls in tests.
