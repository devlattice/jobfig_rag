# JobFit RAG

Evidence-grounded JD-CV pipeline for the **cv-generator** Chrome extension.

Production-style AI system with:

- **FastAPI** — job submission API
- **Celery + Redis** — async pipeline workers
- **Qdrant** — VectorDB (resume chunks + similar JD cache)
- **MinIO / S3** — artifact storage (JD, resume, results)
- **PostgreSQL** — job metadata and audit trail
- **LiteLLM** — pluggable LLM (mock / Ollama / OpenAI / Qwen)
- **Kubernetes manifests** — production deployment picture

## Architecture

```text
cv-generator (future) ──► FastAPI ──► Redis queue ──► Celery worker
                              │                           │
                              ▼                           ▼
                         PostgreSQL              JobFit Pipeline
                                                         │
                    ┌────────────────────────────────────┼────────────────────┐
                    ▼                    ▼               ▼                    ▼
                 Qdrant               MinIO/S3        LiteLLM           Validators
            resume_chunks +      JD/resume/result   local or API      rule_complete
            generation_runs
```

## Pipeline stages

Aligned with `cv-generator/rule/rule_complete.md`:

1. **parse_inputs** — chunk resume, store raw inputs to S3
2. **check_similar_jd** — VectorDB lookup for similar past jobs (GPT-first cache strategy)
3. **extract_jd_skills** — must-have / secondary skills (JSON)
4. **index_resume** — embed + store resume chunks in Qdrant
5. **retrieve_evidence** — hybrid RAG retrieval per JD skills
6. **map_evidence** — skill ↔ resume chunk mapping (no unsupported skills)
7. **generate_cv** — full LLM or adapt from similar run
8. **gap_analysis** — honest missing skills
9. **validate** — grounding + verb repetition checks
10. **persist** — save to S3 + generation_runs collection

## Quick start (Docker Compose)

```bash
cd jobfit-rag
cp .env.example .env
chmod +x scripts/*.sh
./scripts/dev-up.sh
```

Open:

- API docs: http://localhost:8000/docs
- MinIO console: http://localhost:9001 (minioadmin / minioadmin)
- Qdrant: http://localhost:6333

Smoke test:

```bash
./scripts/smoke-test.sh
```

## API usage

```bash
curl -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -d '{
    "job_description": "...",
    "resume": "...",
    "company_name": "Example Corp",
    "role_name": "Senior ML Engineer"
  }'
```

Poll result:

```bash
curl http://localhost:8000/jobs/{job_id}
```

Response includes structured fields for extension integration:

- `professional_summary`
- `experiences[]` (company, role, bullets)
- `skills`
- `gap_analysis`
- `metadata` (filename, coverage, similar-run info)

## LLM configuration

Default is **mock** mode (no API key, works offline for dev).

| Mode | `.env` settings |
|------|----------------|
| **mock** | `LLM_MODE=mock` |
| **Ollama (local)** | `LLM_MODE=ollama`, `LLM_MODEL=qwen2.5:7b`, `LLM_API_BASE=http://host.docker.internal:11434` |
| **OpenAI** | `LLM_MODE=openai`, `LLM_MODEL=gpt-4o-mini`, `LLM_API_KEY=sk-...` |
| **Qwen** | `LLM_MODE=qwen`, `LLM_MODEL=qwen-plus`, `LLM_API_KEY=...` |

## Project layout

```text
jobfit-rag/
├── apps/
│   ├── api/           # FastAPI service
│   └── worker/        # Celery tasks
├── packages/
│   ├── pipeline/      # orchestrator + stages
│   ├── rag/           # chunk, embed, Qdrant
│   ├── llm/           # LiteLLM client
│   ├── storage/       # S3, Redis, Postgres
│   └── models/        # schemas + settings
├── infra/
│   └── k8s/           # Kubernetes manifests
├── datasets/samples/  # sample JD + resume
└── docker-compose.yml
```

## Kubernetes (production picture)

```bash
kubectl apply -f infra/k8s/namespace.yaml
kubectl apply -f infra/k8s/configmap.yaml
kubectl apply -f infra/k8s/secret.yaml
kubectl apply -f infra/k8s/postgres.yaml
kubectl apply -f infra/k8s/redis.yaml
kubectl apply -f infra/k8s/qdrant.yaml
kubectl apply -f infra/k8s/minio.yaml
kubectl apply -f infra/k8s/api-deployment.yaml
kubectl apply -f infra/k8s/worker-deployment.yaml
kubectl apply -f infra/k8s/ingress.yaml
```

Build and load images locally (example):

```bash
docker build -t jobfit-rag-api:latest -f Dockerfile .
docker build -t jobfit-rag-worker:latest -f Dockerfile.worker .
```

For AWS production: replace MinIO with **S3**, Postgres with **RDS**, Redis with **ElastiCache**, Qdrant with **Qdrant Cloud** or self-hosted on EKS.

## cv-generator integration (connected)

The Chrome extension (`cv-generator` v0.11+) calls this API when **Engine = JobFit API**:

1. `POST /jobs` with captured JD + resume
2. Poll `GET /jobs/{id}` until `status=completed`
3. Auto-paste `professional_summary` and `experiences[]` into FlowCV

**Setup:** start this stack (`./scripts/dev-up.sh`), then in the extension popup set API URL to `http://localhost:8000` and click **Save settings**.

ChatGPT mode remains available as a fallback (Engine = ChatGPT).

## License

MIT
