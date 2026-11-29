#!/usr/bin/env bash
# One-command start: creates a venv, installs deps, seeds demo data on first run, serves on :8000
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
[ -f data/fitness.db ] || python -m backend.demo
exec uvicorn backend.app:app --host 127.0.0.1 --port "${PORT:-8000}"
