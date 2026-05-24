from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class PipelineStage(str, Enum):
    PARSE_INPUTS = "parse_inputs"
    CHECK_SIMILAR_JD = "check_similar_jd"
    EXTRACT_JD_SKILLS = "extract_jd_skills"
    INDEX_RESUME = "index_resume"
    RETRIEVE_EVIDENCE = "retrieve_evidence"
    MAP_EVIDENCE = "map_evidence"
    GENERATE_CV = "generate_cv"
    GAP_ANALYSIS = "gap_analysis"
    VALIDATE = "validate"
    PERSIST = "persist"


class CreateJobRequest(BaseModel):
    job_description: str = Field(..., min_length=20)
    resume: str = Field(..., min_length=50)
    company_name: str | None = None
    role_name: str | None = None
    force_full_generation: bool = Field(
        default=False,
        description="Skip similar-JD cache and always run full LLM pipeline",
    )


class ExperienceBlock(BaseModel):
    company: str
    role: str
    dates: str | None = None
    bullets: list[str]


class SkillMapping(BaseModel):
    skill: str
    category: str  # must-have | secondary
    evidence_chunk_ids: list[str] = Field(default_factory=list)
    supported: bool = False


class GapAnalysis(BaseModel):
    missing_skills: list[str] = Field(default_factory=list)
    message: str = ""


class GenerationMetadata(BaseModel):
    company_name: str | None = None
    role_name: str | None = None
    suggested_filename: str | None = None
    salary_expectation: str | None = None
    jd_coverage_pct: float | None = None
    used_similar_run: bool = False
    similar_run_id: str | None = None


class PipelineResult(BaseModel):
    professional_summary: str
    experiences: list[ExperienceBlock]
    skills: list[str] = Field(default_factory=list)
    skill_mappings: list[SkillMapping] = Field(default_factory=list)
    gap_analysis: GapAnalysis
    metadata: GenerationMetadata
    validation_passed: bool = True
    validation_notes: list[str] = Field(default_factory=list)


class JobResponse(BaseModel):
    id: UUID
    status: JobStatus
    stage: PipelineStage | None = None
    created_at: datetime
    updated_at: datetime
    error: str | None = None
    result: PipelineResult | None = None
    trace: dict[str, Any] = Field(default_factory=dict)
