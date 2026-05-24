#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

docker compose up --build -d
echo "JobFit RAG stack is starting."
echo "API:    http://localhost:8000/docs"
echo "MinIO:  http://localhost:9001 (minioadmin/minioadmin)"
echo "Qdrant: http://localhost:6333"
