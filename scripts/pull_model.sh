#!/usr/bin/env bash
set -euo pipefail

MODEL="${OLLAMA_MODEL:-qwen3-vl:4b}"
OLLAMA_URL="${OLLAMA_URL:-http://localhost:11434}"

echo "Pulling model '$MODEL' into Ollama at $OLLAMA_URL..."

if command -v docker >/dev/null 2>&1 && docker compose ps --services --filter "status=running" 2>/dev/null | grep -q "^ollama$"; then
  docker compose exec -T ollama ollama pull "$MODEL"
elif command -v ollama >/dev/null 2>&1; then
  OLLAMA_HOST="$OLLAMA_URL" ollama pull "$MODEL"
else
  curl -fsS -X POST "$OLLAMA_URL/api/pull" \
    -H "Content-Type: application/json" \
    -d "{\"name\": \"$MODEL\"}"
fi

echo "Done pulling '$MODEL'."
