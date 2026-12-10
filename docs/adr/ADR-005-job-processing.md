# ADR-005: launchd and Persistent Jobs

Status: Accepted

## Decision
Use macOS launchd to schedule Python commands and SQLite
to persist background job state.

## Responsibilities
- launchd: scheduling and process startup.
- jobs table: persistent job state and retry metadata.
- Python worker: job execution.

## Constraints
One active database writer initially.

## Future
Reconsider a dedicated queue if concurrency or workload requires it.
