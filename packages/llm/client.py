from __future__ import annotations

import json
import re
from typing import Any

from packages.models.settings import Settings, get_settings


class LLMClient:
    """Unified LLM interface: mock (dev), Ollama (local), OpenAI, Qwen (API)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        mode = self.settings.llm_mode.lower()
        if mode == "mock":
            return self._mock_complete(system, user, json_mode=json_mode)
        return self._litellm_complete(system, user, json_mode=json_mode)

    def _litellm_complete(self, system: str, user: str, *, json_mode: bool) -> str:
        import litellm

        kwargs: dict[str, Any] = {
            "model": self._resolve_model(),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        }
        if self.settings.llm_api_key:
            kwargs["api_key"] = self.settings.llm_api_key
        if self.settings.llm_api_base:
            kwargs["api_base"] = self.settings.llm_api_base
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = litellm.completion(**kwargs)
        return response.choices[0].message.content or ""

    def _resolve_model(self) -> str:
        mode = self.settings.llm_mode.lower()
        model = self.settings.llm_model
        if mode == "ollama" and not model.startswith("ollama/"):
            return f"ollama/{model}"
        if mode == "qwen" and not model.startswith("dashscope/"):
            return f"dashscope/{model}"
        return model

    def _mock_complete(self, system: str, user: str, *, json_mode: bool) -> str:
        if json_mode:
            if "must-have" in user.lower() or "skills" in user.lower():
                skills = _extract_keywords(user, limit=8)
                payload = {
                    "must_have": skills[:5],
                    "secondary": skills[5:8],
                    "role_name": "Senior Machine Learning Engineer",
                    "company_name": "Example Corp",
                }
                return json.dumps(payload)
            if "evidence" in user.lower() or "map" in user.lower():
                skills = _extract_keywords(user, limit=6)
                mappings = [
                    {"skill": s, "category": "must-have", "chunk_ids": [f"chunk-{i}"], "supported": True}
                    for i, s in enumerate(skills)
                ]
                return json.dumps({"mappings": mappings})
            if "summary" in user.lower() or "cv" in user.lower():
                payload = {
                    "professional_summary": (
                        "ML engineer with production experience delivering scalable pipelines, "
                        "RAG systems, and cloud-native deployments."
                    ),
                    "experiences": [
                        {
                            "company": "Recent Company",
                            "role": "Senior ML Engineer",
                            "dates": "2022 – Present",
                            "bullets": [
                                "Built production RAG pipeline serving evidence-grounded CV tailoring.",
                                "Deployed FastAPI and Celery workers on Kubernetes with Redis and Qdrant.",
                            ],
                        }
                    ],
                    "skills": skills[:12] if (skills := _extract_keywords(user, limit=12)) else [],
                }
                return json.dumps(payload)
            return json.dumps({"ok": True})

        return (
            "Mock LLM response. Set LLM_MODE=openai|ollama|qwen with credentials for real output."
        )


def _extract_keywords(text: str, limit: int = 8) -> list[str]:
    candidates = re.findall(r"\b[A-Z][a-zA-Z0-9+#.\-/]{1,30}\b", text)
    seen: set[str] = set()
    result: list[str] = []
    for word in candidates:
        key = word.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(word)
        if len(result) >= limit:
            break
    defaults = ["Python", "PyTorch", "Kubernetes", "Redis", "RAG", "FastAPI", "AWS", "Docker"]
    for item in defaults:
        if len(result) >= limit:
            break
        if item.lower() not in seen:
            result.append(item)
            seen.add(item.lower())
    return result[:limit]
