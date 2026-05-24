from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql://jobfit:jobfit@localhost:5432/jobfit"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection_resume: str = "resume_chunks"
    qdrant_collection_runs: str = "generation_runs"

    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "jobfit"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = False

    llm_mode: str = "mock"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = ""
    llm_api_base: str = ""

    embed_model: str = "BAAI/bge-small-en-v1.5"
    embed_dimension: int = 384

    similar_jd_threshold: float = 0.85
    max_retrieval_chunks: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
