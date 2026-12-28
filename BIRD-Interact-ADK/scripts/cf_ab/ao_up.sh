#!/bin/bash
# Usage: ao_up.sh <arm>: starts what the Auto Ontology seed needs (its store) and checks the models AO's .env
# names. No LLM call but one short ping per model. Stop afterwards with: docker stop ao-postgres.
set -euo pipefail
v="${1:?arm}"; . "$(dirname "$0")/arm.sh"; . "$S/ao_env.sh"
docker start ao-postgres > /dev/null
for i in $(seq 30); do docker exec ao-postgres pg_isready -q -U postgres && break; sleep 1; done
docker exec ao-postgres pg_isready -U postgres
if [ "$(docker exec ao-postgres psql -U postgres -tAc "select 1 from pg_database where datname='$POSTGRES_DATABASE'")" != 1 ]; then
  docker exec ao-postgres psql -U postgres -qc "CREATE DATABASE $POSTGRES_DATABASE"; (cd "$AO" && .venv/bin/alembic upgrade head | tail -1)
fi
echo "store: $POSTGRES_DATABASE at $(cd "$AO" && .venv/bin/alembic current 2>/dev/null | tail -1)"
for k in REASONING NON_REASONING; do
  u="$(ao_val ${k}_ENDPOINT)"; m="$(ao_val ${k}_MODEL)"
  r=$(curl -s -m 60 "${u%/}/chat/completions" -H "Authorization: Bearer $(ao_val ${k}_API_KEY)" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply OK\"}],\"max_completion_tokens\":16}") || true
  echo "$r" | jq -e '.choices[0].message' > /dev/null && echo "llm $k: $m answers" || { echo "FAIL llm $k ($m): $(echo "$r" | cut -c1-300)"; bad=1; }
done
u="$(ao_val EMBED_ENDPOINT)"; m="$(ao_val EMBED_MODEL)"
e=$(curl -s -m 60 "${u%/}/embeddings" -H "Authorization: Bearer $(ao_val EMBED_API_KEY)" -H 'Content-Type: application/json' -d "{\"model\":\"$m\",\"input\":[\"ping\"]}") || true
echo "$e" | jq -e '.data[0].embedding | length > 0' > /dev/null && echo "embed: $m answers" || { echo "FAIL embed ($m): $(echo "$e" | cut -c1-300)"; bad=1; }
r="$(ao_rerank)"; echo "rerank (optional): $r"; [ "$r" = up ] || echo "  the seed will skip it"
(cd "$AO" && .venv/bin/python "$S/ao_seed.py" --no-log --schema public --dry-run 2>&1 | tail -6)
[ -z "${bad:-}" ] || { echo "NOT READY: a model endpoint in $AO/.env"; exit 1; }
echo "AO READY"
