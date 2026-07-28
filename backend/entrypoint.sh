#!/bin/bash
set -e

PORT="${PORT:-8000}"
HOST="${HOST:-0.0.0.0}"
WORKERS="${WORKERS:-2}"

echo "[Vox AI Receptionist] Starting Production Uvicorn Server on ${HOST}:${PORT} (${WORKERS} workers)..."
exec uvicorn main:app --host "$HOST" --port "$PORT" --workers "$WORKERS"
