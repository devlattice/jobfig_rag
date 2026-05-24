#!/usr/bin/env bash
set -euo pipefail

API="${JOBFIT_API:-http://localhost:8000}"
JD="$(cat datasets/samples/sample_jd.txt)"
RESUME="$(cat datasets/samples/sample_resume.txt)"

echo "Creating job..."
JOB_ID=$(curl -s -X POST "$API/jobs" \
  -H "Content-Type: application/json" \
  -d "$(jq -n --arg jd "$JD" --arg resume "$RESUME" \
    '{job_description:$jd, resume:$resume, company_name:"Example Corp", role_name:"Senior ML Engineer"}')" \
  | jq -r '.id')

echo "Job ID: $JOB_ID"

for i in $(seq 1 30); do
  STATUS=$(curl -s "$API/jobs/$JOB_ID" | jq -r '.status')
  STAGE=$(curl -s "$API/jobs/$JOB_ID" | jq -r '.stage // "n/a"')
  echo "[$i] status=$STATUS stage=$STAGE"
  if [[ "$STATUS" == "completed" || "$STATUS" == "failed" ]]; then
  curl -s "$API/jobs/$JOB_ID" | jq .
    exit 0
  fi
  sleep 2
done

echo "Timed out waiting for job completion"
exit 1
