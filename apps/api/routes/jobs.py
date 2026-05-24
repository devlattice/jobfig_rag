from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from apps.worker.tasks import run_jobfit_pipeline
from packages.models.schemas import CreateJobRequest, JobResponse, JobStatus
from packages.storage.db import create_job, get_job, to_job_response

router = APIRouter()


@router.post("", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
def create_job_endpoint(payload: CreateJobRequest) -> JobResponse:
    job = create_job(
        job_description=payload.job_description,
        resume=payload.resume,
        company_name=payload.company_name,
        role_name=payload.role_name,
        force_full_generation=payload.force_full_generation,
    )
    run_jobfit_pipeline.delay(job.id)
    return to_job_response(job)


@router.get("/{job_id}", response_model=JobResponse)
def get_job_endpoint(job_id: UUID) -> JobResponse:
    job = get_job(str(job_id))
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return to_job_response(job)


@router.get("", response_model=dict)
def list_jobs_info() -> dict:
    return {
        "message": "Submit POST /jobs with job_description and resume.",
        "statuses": [s.value for s in JobStatus],
    }
