#!/usr/bin/env bash
# One-command dev start (Linux/macOS). Windows: see README "Run it".
set -e
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
( cd backend && pip install -q -r requirements.txt && uvicorn app.main:app --port 8000 ) &
API=$!
trap "kill $API 2>/dev/null" EXIT
cd frontend && [ -d node_modules ] || npm install
npm run dev
