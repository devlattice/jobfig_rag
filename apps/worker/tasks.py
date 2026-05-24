from __future__ import annotations

import traceback

from apps.worker.celery_app import celery_app
from packages.models.schemas import JobStatus
from packages.pipeline.orchestrator import JobFitPipeline, PipelineContext
from packages.storage.db import get_job, update_job


@celery_app.task(name="run_jobfit_pipeline", bind=True, max_retries=2)
def run_jobfit_pipeline(self, job_id: str) -> dict:
    job = get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")

    update_job(job_id, status=JobStatus.RUNNING, stage="starting")

    ctx = PipelineContext(
        job_id=job_id,
        job_description=job.job_description,
        resume=job.resume,
        company_name=job.company_name,
        role_name=job.role_name,
        force_full_generation=job.force_full_generation == "true",
    )

    try:
        pipeline = JobFitPipeline()
        result = pipeline.run(ctx)
        update_job(
            job_id,
            status=JobStatus.COMPLETED,
            stage="completed",
            result=result,
            trace=ctx.trace,
        )
        return {"job_id": job_id, "status": JobStatus.COMPLETED.value}
    except Exception as exc:
        update_job(
            job_id,
            status=JobStatus.FAILED,
            stage="failed",
            error=str(exc),
            trace={**ctx.trace, "error_trace": traceback.format_exc()},
        )
        raise self.retry(exc=exc, countdown=5) from exc
