#!/usr/bin/env bash
cd "$(dirname "$0")/.." || exit 1
exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8008}"
