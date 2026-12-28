# Source this: the environment the Auto Ontology seed needs for database $DB. Reads secrets at run time; holds none.
# Models and endpoints (REASONING_*, NON_REASONING_*, EMBED_*) are AO's own .env: change them there, never here.
AO="${AO_HOME:-$HOME/go/src/github.com/NVIDIA/auto-ontology}"
export POSTGRES_DATABASE="${AO_STORE_DB:-ao_bird_cf_${DB:?}}"   # AO's own store, one per database, on the ao-postgres container (:5434)
export CONNECTION_STRINGS="$(grep -m1 '^CONNECTION_STRINGS=' "$AO/.env" | cut -d= -f2- | cut -d, -f1 | sed -E "s#/[^/]+\$#/$DB#")"
ao_val() { grep -m1 "^$1=" "$AO/.env" | cut -d= -f2-; }
# Prints "up" or "down (<why>)". The reranker is optional: AO only uses it to pick which term owns a bridge-table draft.
ao_rerank() { (cd "$AO" && .venv/bin/python - 2>/dev/null <<'PY'
from dotenv import load_dotenv
load_dotenv(".env")
import auto_ontology.utils.rerank as r
r._TIMEOUT_S = 8
try:
    hits = r.rerank_hits("fruit", [{"text": "apple"}, {"text": "car"}], **r.get_rerank_kwargs())
    print("up" if hits[0]["_rerank_score"] > float("-inf") else "down (no scores)")
except Exception as e:
    print(f"down ({getattr(getattr(e, 'response', None), 'status_code', type(e).__name__)})")
PY
) || echo "down (check failed)"; }
