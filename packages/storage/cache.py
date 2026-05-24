from __future__ import annotations

import json
from typing import Any

import redis

from packages.models.settings import Settings, get_settings


class RedisCache:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = redis.from_url(self.settings.redis_url, decode_responses=True)

    def set_job_stage(self, job_id: str, stage: str, extra: dict[str, Any] | None = None) -> None:
        payload = {"stage": stage, **(extra or {})}
        self.client.hset(f"jobfit:job:{job_id}", mapping={"stage": stage, "trace": json.dumps(payload)})

    def get_job_trace(self, job_id: str) -> dict[str, Any]:
        raw = self.client.hget(f"jobfit:job:{job_id}", "trace")
        if not raw:
            return {}
        return json.loads(raw)
