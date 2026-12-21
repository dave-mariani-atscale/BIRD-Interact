#!/bin/bash
# Usage: ao_up.sh: starts what the Auto Ontology seed needs (its store and the LLM proxy) and checks each. No LLM call
# but one 1-token ping. Stop afterwards with: docker stop ao-postgres; pkill -f 'litellm --config'.
set -euo pipefail
S="$(cd "$(dirname "$0")" && pwd)"; ADK="$(cd "$S/../.." && pwd)"; . "$S/ao_env.sh"
docker start ao-postgres > /dev/null
for i in $(seq 30); do docker exec ao-postgres pg_isready -q -U postgres && break; sleep 1; done
docker exec ao-postgres pg_isready -U postgres
if [ "$(docker exec ao-postgres psql -U postgres -tAc "select 1 from pg_database where datname='$POSTGRES_DATABASE'")" != 1 ]; then
  docker exec ao-postgres psql -U postgres -qc "CREATE DATABASE $POSTGRES_DATABASE"; (cd "$AO" && .venv/bin/alembic upgrade head | tail -1)
fi
echo "store: $POSTGRES_DATABASE at $(cd "$AO" && .venv/bin/alembic current 2>/dev/null | tail -1)"
if ! curl -sf -m 3 http://127.0.0.1:4010/health/liveliness > /dev/null; then
  OPENAI_API_KEY="$(grep -m1 '^OPENAI_API_KEY=' "$ADK/.env" | cut -d= -f2- | tr -d ' \t"'\''')" LITELLM_MASTER_KEY="$REASONING_API_KEY" \
    nohup "$AO_LLM_DIR/litellm-venv/bin/litellm" --config "$AO_LLM_DIR/litellm.yaml" --host 127.0.0.1 --port 4010 >> "$AO_LLM_DIR/litellm.log" 2>&1 &
  disown
  for i in $(seq 40); do curl -sf -m 2 http://127.0.0.1:4010/health/liveliness > /dev/null && break; sleep 1; done
fi
curl -sf -m 5 http://127.0.0.1:4010/health/liveliness > /dev/null && echo "proxy: up on :4010"
r=$(curl -s -m 60 "$REASONING_ENDPOINT/chat/completions" -H "Authorization: Bearer $REASONING_API_KEY" -H 'Content-Type: application/json' \
  -d "{\"model\":\"$REASONING_MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply OK\"}],\"max_completion_tokens\":16}")
echo "$r" | jq -e '.choices[0].message' > /dev/null && echo "llm: $REASONING_MODEL answers" || { echo "FAIL llm: $(echo "$r" | cut -c1-300)"; exit 1; }
EK="$(grep -m1 '^EMBED_API_KEY=' "$AO/.env" | cut -d= -f2-)"; EE="$(grep -m1 '^EMBED_ENDPOINT=' "$AO/.env" | cut -d= -f2-)"
e=$(curl -s -m 60 "$EE/embeddings" -H "Authorization: Bearer $EK" -H 'Content-Type: application/json' -d "{\"model\":\"$EMBED_MODEL\",\"input\":[\"ping\"],\"input_type\":\"query\"}") || true
echo "$e" | jq -e '.data[0].embedding | length > 0' > /dev/null && echo "embed: $EMBED_MODEL answers" || { echo "FAIL embed: $(echo "$e" | cut -c1-300)"; bad=1; }
(cd "$AO" && .venv/bin/python "$S/ao_seed.py" --no-log --schema public --dry-run 2>&1 | tail -6)
[ -z "${bad:-}" ] || { echo "NOT READY: embedding endpoint"; exit 1; }
echo "AO READY"
