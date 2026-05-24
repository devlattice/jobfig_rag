from __future__ import annotations

import json
from typing import Any

import boto3
from botocore.client import Config

from packages.models.settings import Settings, get_settings


class ObjectStore:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = boto3.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint,
            aws_access_key_id=self.settings.s3_access_key,
            aws_secret_access_key=self.settings.s3_secret_key,
            region_name=self.settings.s3_region,
            config=Config(signature_version="s3v4"),
            use_ssl=self.settings.s3_use_ssl,
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.settings.s3_bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.settings.s3_bucket)

    def put_json(self, key: str, payload: dict[str, Any]) -> str:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.client.put_object(
            Bucket=self.settings.s3_bucket,
            Key=key,
            Body=body,
            ContentType="application/json",
        )
        return key

    def put_text(self, key: str, text: str) -> str:
        self.client.put_object(
            Bucket=self.settings.s3_bucket,
            Key=key,
            Body=text.encode("utf-8"),
            ContentType="text/plain; charset=utf-8",
        )
        return key

    def get_json(self, key: str) -> dict[str, Any]:
        obj = self.client.get_object(Bucket=self.settings.s3_bucket, Key=key)
        return json.loads(obj["Body"].read().decode("utf-8"))
