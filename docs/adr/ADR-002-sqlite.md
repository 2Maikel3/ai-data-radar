# ADR-002: SQLite for the MVP

Status: Accepted

## Decision
Use SQLite with SQLAlchemy and Alembic.

## Configuration requirements
- WAL mode.
- Foreign keys enabled on every connection.
- Explicit transaction boundaries.
- Database migrations.
- Consistent backup strategy.

## Constraints
Initially support one application instance and one database writer.

## Future
Evaluate PostgreSQL when remote access, concurrent writers
or multi-user functionality becomes necessary.
