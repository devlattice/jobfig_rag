from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from packages.models.schemas import JobResponse, JobStatus, PipelineResult
from packages.models.settings import get_settings


class Base(DeclarativeBase):
    pass


class JobRecord(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default=JobStatus.PENDING.value)
    stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    job_description: Mapped[str] = mapped_column(Text)
    resume: Mapped[str] = mapped_column(Text)
    company_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    role_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    force_full_generation: Mapped[str] = mapped_column(String(8), default="false")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    trace_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


settings = get_settings()
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def create_job(
    *,
    job_description: str,
    resume: str,
    company_name: str | None,
    role_name: str | None,
    force_full_generation: bool,
) -> JobRecord:
    job = JobRecord(
        id=str(uuid4()),
        status=JobStatus.PENDING.value,
        job_description=job_description,
        resume=resume,
        company_name=company_name,
        role_name=role_name,
        force_full_generation="true" if force_full_generation else "false",
    )
    with SessionLocal() as session:
        session.add(job)
        session.commit()
        session.refresh(job)
        return job


def get_job(job_id: str) -> JobRecord | None:
    with SessionLocal() as session:
        return session.get(JobRecord, job_id)


def update_job(
    job_id: str,
    *,
    status: JobStatus | None = None,
    stage: str | None = None,
    error: str | None = None,
    result: PipelineResult | None = None,
    trace: dict | None = None,
) -> JobRecord | None:
    with SessionLocal() as session:
        job = session.get(JobRecord, job_id)
        if not job:
            return None
        if status is not None:
            job.status = status.value
        if stage is not None:
            job.stage = stage
        if error is not None:
            job.error = error
        if result is not None:
            job.result_json = result.model_dump_json()
        if trace is not None:
            job.trace_json = json.dumps(trace)
        job.updated_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(job)
        return job


def to_job_response(job: JobRecord) -> JobResponse:
    result = None
    if job.result_json:
        result = PipelineResult.model_validate_json(job.result_json)
    trace = json.loads(job.trace_json) if job.trace_json else {}
    return JobResponse(
        id=UUID(job.id),
        status=JobStatus(job.status),
        stage=job.stage,
        created_at=job.created_at,
        updated_at=job.updated_at,
        error=job.error,
        result=result,
        trace=trace,
    )
