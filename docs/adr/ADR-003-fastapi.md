# ADR-003: FastAPI Backend

Status: Accepted

## Decision
Use Python 3.12, FastAPI and Pydantic.

## Rationale
- Python ecosystem for AI and data engineering.
- Typed request and response validation.
- Automatic OpenAPI documentation.
- Separation between API and business logic.

## Consequences
The API must not contain ingestion or AI business logic directly.
