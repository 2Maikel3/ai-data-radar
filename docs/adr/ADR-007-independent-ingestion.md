# ADR-007: Independent Data Ingestion

Status: Accepted

## Decision
Data acquisition must operate independently from AI analysis.

## Rationale
External AI provider failures must not stop source ingestion.

## Consequences
- Raw source metadata is persisted first.
- AI analysis is scheduled separately.
- Failed analyses can be retried.
- Ingestion remains reproducible.
