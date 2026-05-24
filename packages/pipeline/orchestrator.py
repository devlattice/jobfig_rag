from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from packages.llm.client import LLMClient
from packages.models.schemas import (
    ExperienceBlock,
    GapAnalysis,
    GenerationMetadata,
    PipelineResult,
    PipelineStage,
    SkillMapping,
)
from packages.models.settings import Settings, get_settings
from packages.rag.chunker import chunk_resume
from packages.rag.vectorstore import VectorStore
from packages.storage.cache import RedisCache
from packages.storage.s3 import ObjectStore


@dataclass
class PipelineContext:
    job_id: str
    job_description: str
    resume: str
    company_name: str | None = None
    role_name: str | None = None
    force_full_generation: bool = False
    trace: dict[str, Any] = field(default_factory=dict)
    chunks: list[dict[str, Any]] = field(default_factory=list)
    retrieved_chunks: list[dict[str, Any]] = field(default_factory=list)
    must_have_skills: list[str] = field(default_factory=list)
    secondary_skills: list[str] = field(default_factory=list)
    skill_mappings: list[SkillMapping] = field(default_factory=list)
    similar_run: dict[str, Any] | None = None
    used_similar_run: bool = False


class JobFitPipeline:
    """Evidence-grounded JD-CV pipeline aligned with cv-generator rule_complete.md."""

    def __init__(
        self,
        settings: Settings | None = None,
        llm: LLMClient | None = None,
        vector_store: VectorStore | None = None,
        object_store: ObjectStore | None = None,
        cache: RedisCache | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or LLMClient(self.settings)
        self.vector_store = vector_store or VectorStore(self.settings)
        self.object_store = object_store or ObjectStore(self.settings)
        self.cache = cache or RedisCache(self.settings)

    def run(self, ctx: PipelineContext) -> PipelineResult:
        self.vector_store.ensure_collections()
        stages = [
            (PipelineStage.PARSE_INPUTS, self._parse_inputs),
            (PipelineStage.CHECK_SIMILAR_JD, self._check_similar_jd),
            (PipelineStage.EXTRACT_JD_SKILLS, self._extract_jd_skills),
            (PipelineStage.INDEX_RESUME, self._index_resume),
            (PipelineStage.RETRIEVE_EVIDENCE, self._retrieve_evidence),
            (PipelineStage.MAP_EVIDENCE, self._map_evidence),
            (PipelineStage.GENERATE_CV, self._generate_cv),
            (PipelineStage.GAP_ANALYSIS, self._gap_analysis),
            (PipelineStage.VALIDATE, self._validate),
            (PipelineStage.PERSIST, self._persist),
        ]

        result: PipelineResult | None = None
        for stage, handler in stages:
            self.cache.set_job_stage(ctx.job_id, stage.value)
            ctx.trace[stage.value] = {"status": "running"}
            stage_result = handler(ctx)
            ctx.trace[stage.value] = {"status": "completed"}
            if stage_result is not None:
                result = stage_result

        if result is None:
            raise RuntimeError("Pipeline did not produce a result")
        return result

    def _parse_inputs(self, ctx: PipelineContext) -> PipelineResult | None:
        ctx.chunks = [
            {"id": c.id, "text": c.text, "section": c.section, "metadata": c.metadata}
            for c in chunk_resume(ctx.resume)
        ]
        self.object_store.put_text(f"jobs/{ctx.job_id}/resume.txt", ctx.resume)
        self.object_store.put_text(f"jobs/{ctx.job_id}/jd.txt", ctx.job_description)
        ctx.trace["chunk_count"] = len(ctx.chunks)
        return None

    def _check_similar_jd(self, ctx: PipelineContext) -> PipelineResult | None:
        if ctx.force_full_generation:
            return None
        similar = self.vector_store.find_similar_run(
            ctx.job_description,
            threshold=self.settings.similar_jd_threshold,
        )
        if similar:
            ctx.similar_run = similar
            ctx.used_similar_run = True
            ctx.trace["similar_run_id"] = similar.get("run_id")
            ctx.trace["similarity_score"] = similar.get("score")
        return None

    def _extract_jd_skills(self, ctx: PipelineContext) -> PipelineResult | None:
        if ctx.used_similar_run and ctx.similar_run:
            prior = ctx.similar_run.get("result", {})
            ctx.must_have_skills = prior.get("must_have_skills", [])
            ctx.secondary_skills = prior.get("secondary_skills", [])
            if not ctx.must_have_skills:
                ctx.used_similar_run = False
            return None

        system = (
            "Extract job skills from the JD. Return JSON with keys: "
            "must_have (array), secondary (array), role_name, company_name. "
            "Never invent skills not present in the JD."
        )
        user = f"JD:\n{ctx.job_description[:6000]}"
        raw = self.llm.complete(system, user, json_mode=True)
        data = json.loads(raw)
        ctx.must_have_skills = [str(s) for s in data.get("must_have", [])][:15]
        ctx.secondary_skills = [str(s) for s in data.get("secondary", [])][:15]
        if not ctx.role_name:
            ctx.role_name = data.get("role_name")
        if not ctx.company_name:
            ctx.company_name = data.get("company_name")
        return None

    def _index_resume(self, ctx: PipelineContext) -> PipelineResult | None:
        self.vector_store.upsert_resume_chunks(ctx.job_id, ctx.chunks)
        return None

    def _retrieve_evidence(self, ctx: PipelineContext) -> PipelineResult | None:
        query = ", ".join(ctx.must_have_skills) or ctx.job_description[:500]
        ctx.retrieved_chunks = self.vector_store.search_resume_chunks(
            query,
            limit=self.settings.max_retrieval_chunks,
        )
        return None

    def _map_evidence(self, ctx: PipelineContext) -> PipelineResult | None:
        if ctx.used_similar_run and ctx.similar_run:
            prior_mappings = ctx.similar_run.get("result", {}).get("skill_mappings", [])
            ctx.skill_mappings = [SkillMapping.model_validate(m) for m in prior_mappings]
            if ctx.skill_mappings:
                return None

        chunk_lookup = {c["id"]: c for c in ctx.retrieved_chunks}
        evidence_text = "\n\n".join(
            f"[{c['id']}] {c.get('text', '')}" for c in ctx.retrieved_chunks
        )
        skills = [{"skill": s, "category": "must-have"} for s in ctx.must_have_skills]
        skills += [{"skill": s, "category": "secondary"} for s in ctx.secondary_skills]

        system = (
            "Map JD skills to resume evidence chunks. Return JSON: "
            '{"mappings":[{"skill":"","category":"must-have|secondary","chunk_ids":[],"supported":bool}]}. '
            "Set supported=true only when evidence explicitly supports the skill."
        )
        user = f"Skills:\n{json.dumps(skills)}\n\nEvidence:\n{evidence_text[:8000]}"
        raw = self.llm.complete(system, user, json_mode=True)
        data = json.loads(raw)
        mappings: list[SkillMapping] = []
        for item in data.get("mappings", []):
            chunk_ids = [str(x) for x in item.get("chunk_ids", [])]
            supported = bool(item.get("supported")) and any(cid in chunk_lookup for cid in chunk_ids)
            mappings.append(
                SkillMapping(
                    skill=str(item.get("skill", "")),
                    category=str(item.get("category", "must-have")),
                    evidence_chunk_ids=chunk_ids,
                    supported=supported,
                )
            )
        ctx.skill_mappings = mappings
        return None

    def _generate_cv(self, ctx: PipelineContext) -> PipelineResult | None:
        if ctx.used_similar_run and ctx.similar_run:
            prior = ctx.similar_run.get("result", {})
            if prior.get("professional_summary") and prior.get("experiences"):
                ctx.trace["generation_mode"] = "adapt_similar_run"
                return self._build_result_from_payload(ctx, prior)

        evidence = "\n\n".join(
            f"[{c['id']}] {c.get('text', '')}" for c in ctx.retrieved_chunks
        )
        supported_skills = [m.skill for m in ctx.skill_mappings if m.supported]

        system = (
            "Generate an ATS-optimized CV revision using ONLY provided resume evidence. "
            "Never invent companies, tools, metrics, or roles. "
            "Return JSON with keys: professional_summary, experiences (array of "
            "{company, role, dates, bullets}), skills (array)."
        )
        user = (
            f"JD:\n{ctx.job_description[:4000]}\n\n"
            f"Supported skills:\n{json.dumps(supported_skills)}\n\n"
            f"Resume evidence:\n{evidence[:10000]}\n\n"
            f"Original resume:\n{ctx.resume[:8000]}"
        )
        raw = self.llm.complete(system, user, json_mode=True)
        data = json.loads(raw)
        ctx.trace["generation_mode"] = "full_llm"
        return self._build_result_from_payload(ctx, data)

    def _build_result_from_payload(self, ctx: PipelineContext, data: dict[str, Any]) -> PipelineResult:
        experiences = [
            ExperienceBlock(
                company=str(item.get("company", "Unknown")),
                role=str(item.get("role", "Unknown")),
                dates=item.get("dates"),
                bullets=[str(b) for b in item.get("bullets", []) if str(b).strip()],
            )
            for item in data.get("experiences", [])
        ]
        skills = [str(s) for s in data.get("skills", [])]
        if not skills:
            skills = [m.skill for m in ctx.skill_mappings if m.supported]

        supported_count = sum(1 for m in ctx.skill_mappings if m.supported)
        total_must_have = max(len(ctx.must_have_skills), 1)
        coverage = round((supported_count / total_must_have) * 100, 1)

        metadata = GenerationMetadata(
            company_name=ctx.company_name,
            role_name=ctx.role_name,
            suggested_filename=_suggest_filename(ctx.company_name, ctx.role_name),
            salary_expectation=data.get("salary_expectation"),
            jd_coverage_pct=coverage,
            used_similar_run=ctx.used_similar_run,
            similar_run_id=(ctx.similar_run or {}).get("run_id"),
        )

        ctx._draft_result = PipelineResult(
            professional_summary=str(data.get("professional_summary", "")).strip(),
            experiences=experiences,
            skills=skills[:25],
            skill_mappings=ctx.skill_mappings,
            gap_analysis=GapAnalysis(),
            metadata=metadata,
            validation_passed=True,
            validation_notes=[],
        )
        return ctx._draft_result  # type: ignore[attr-defined]

    def _gap_analysis(self, ctx: PipelineContext) -> PipelineResult | None:
        draft: PipelineResult = ctx._draft_result  # type: ignore[attr-defined]
        supported = {m.skill.lower() for m in ctx.skill_mappings if m.supported}
        missing = [s for s in ctx.must_have_skills if s.lower() not in supported]
        message = (
            "All must-have JD skills are covered in experience."
            if not missing
            else "Honest gaps vs JD."
        )
        draft.gap_analysis = GapAnalysis(missing_skills=missing, message=message)
        return draft

    def _validate(self, ctx: PipelineContext) -> PipelineResult | None:
        draft: PipelineResult = ctx._draft_result  # type: ignore[attr-defined]
        notes: list[str] = []
        resume_lower = ctx.resume.lower()

        for exp in draft.experiences:
            for bullet in exp.bullets:
                tokens = [t for t in re.findall(r"[a-z0-9+#]{3,}", bullet.lower()) if len(t) > 3]
                overlap = sum(1 for t in tokens[:8] if t in resume_lower)
                if tokens and overlap == 0:
                    notes.append(f"Bullet may lack resume grounding: {bullet[:80]}...")

        verbs = [
            "built",
            "implemented",
            "designed",
            "developed",
            "delivered",
            "engineered",
            "deployed",
            "optimized",
        ]
        counts: dict[str, int] = {}
        for exp in draft.experiences:
            for bullet in exp.bullets:
                first = bullet.split()[0].lower().rstrip(".,;")
                if first in verbs:
                    counts[first] = counts.get(first, 0) + 1
        for verb, count in counts.items():
            if count > 2:
                notes.append(f"Verb repetition: '{verb}' used {count} times")

        draft.validation_notes = notes
        draft.validation_passed = len(notes) == 0
        return draft

    def _persist(self, ctx: PipelineContext) -> PipelineResult:
        draft: PipelineResult = ctx._draft_result  # type: ignore[attr-defined]
        payload = {
            "must_have_skills": ctx.must_have_skills,
            "secondary_skills": ctx.secondary_skills,
            "professional_summary": draft.professional_summary,
            "experiences": [e.model_dump() for e in draft.experiences],
            "skills": draft.skills,
            "skill_mappings": [m.model_dump() for m in draft.skill_mappings],
            "gap_analysis": draft.gap_analysis.model_dump(),
            "metadata": draft.metadata.model_dump(),
        }
        self.object_store.put_json(f"jobs/{ctx.job_id}/result.json", payload)
        self.vector_store.store_generation_run(
            job_id=ctx.job_id,
            jd_text=ctx.job_description,
            result=payload,
        )
        return draft


def _suggest_filename(company: str | None, role: str | None) -> str:
    parts = [p for p in [company, role] if p]
    if not parts:
        return "tailored_cv.pdf"
    slug = "_".join(re.sub(r"[^a-zA-Z0-9]+", "_", p).strip("_").lower() for p in parts)
    return f"{slug}.pdf"
