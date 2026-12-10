from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from database.models.job import Job


class JobRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        job_type: str,
        payload: dict | None = None,
        scheduled_at: datetime | None = None,
        max_attempts: int = 3,
        idempotency_key: str | None = None,
    ) -> Job:
        if max_attempts <= 0:
            raise ValueError("max_attempts must be positive")

        job = Job(
            job_type=job_type,
            payload=payload or {},
            scheduled_at=scheduled_at or datetime.now(UTC),
            max_attempts=max_attempts,
            idempotency_key=idempotency_key,
        )
        self.session.add(job)
        self.session.flush()
        return job

    def get_by_id(self, job_id: UUID) -> Job | None:
        return self.session.get(Job, job_id)

    def list_jobs(
        self,
        *,
        job_type: str | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Job]:
        if limit <= 0 or offset < 0:
            raise ValueError("Invalid pagination")

        statement = select(Job)

        if job_type is not None:
            statement = statement.where(Job.job_type == job_type)
        if status is not None:
            statement = statement.where(Job.status == status)

        statement = (
            statement.order_by(Job.scheduled_at, Job.created_at, Job.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(statement).all())

    def claim_next(
        self,
        *,
        lease_seconds: int = 300,
        now: datetime | None = None,
    ) -> Job | None:
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")

        current_time = now or datetime.now(UTC)

        eligible = (
            select(Job.id)
            .where(
                Job.status == "pending",
                Job.scheduled_at <= current_time,
                Job.attempts < Job.max_attempts,
                or_(
                    Job.locked_until.is_(None),
                    Job.locked_until <= current_time,
                ),
            )
            .order_by(Job.scheduled_at, Job.created_at, Job.id)
            .limit(1)
        )

        job_id = self.session.scalar(eligible)
        if job_id is None:
            return None

        result = self.session.execute(
            update(Job)
            .where(
                Job.id == job_id,
                Job.status == "pending",
                Job.scheduled_at <= current_time,
                Job.attempts < Job.max_attempts,
                or_(
                    Job.locked_until.is_(None),
                    Job.locked_until <= current_time,
                ),
            )
            .values(
                status="running",
                started_at=current_time,
                locked_until=current_time + timedelta(seconds=lease_seconds),
                attempts=Job.attempts + 1,
            )
            .execution_options(synchronize_session=False)
        )

        if result.rowcount != 1:
            return None

        job = self.session.get(Job, job_id)
        if job is not None:
            self.session.refresh(job)

        return job

    def mark_completed(self, job_id: UUID) -> Job | None:
        current_time = datetime.now(UTC)

        result = self.session.execute(
            update(Job)
            .where(Job.id == job_id, Job.status == "running")
            .values(
                status="completed",
                finished_at=current_time,
                locked_until=None,
                error_message=None,
            )
            .execution_options(synchronize_session=False)
        )

        if result.rowcount != 1:
            return None

        job = self.session.get(Job, job_id)
        if job is not None:
            self.session.refresh(job)

        return job

    def mark_failed(
        self,
        job_id: UUID,
        *,
        error_message: str,
        retry_at: datetime | None = None,
    ) -> Job | None:
        job = self.get_by_id(job_id)
        if job is None or job.status != "running":
            return None

        should_retry = retry_at is not None and job.attempts < job.max_attempts

        job.status = "pending" if should_retry else "failed"
        job.scheduled_at = retry_at if should_retry else job.scheduled_at
        job.finished_at = None if should_retry else datetime.now(UTC)
        job.locked_until = None
        job.error_message = error_message[:2000]

        self.session.flush()
        return job
