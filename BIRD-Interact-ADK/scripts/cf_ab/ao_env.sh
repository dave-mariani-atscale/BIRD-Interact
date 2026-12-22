# Source this: the environment the Auto Ontology seed needs for database $DB. Reads secrets at run time; holds none.
AO="${AO_HOME:-$HOME/go/src/github.com/NVIDIA/auto-ontology}"; AO_LLM_DIR="${AO_LLM_DIR:-$HOME/.cache/financial-queries-demo}"
export POSTGRES_DATABASE="${AO_STORE_DB:-ao_bird_cf_${DB:?}}"   # AO's own store, one per database, on the ao-postgres container (:5434)
export CONNECTION_STRINGS="$(grep -m1 '^CONNECTION_STRINGS=' "$AO/.env" | cut -d= -f2- | cut -d, -f1 | sed -E "s#/[^/]+\$#/$DB#")"
export REASONING_ENDPOINT=http://127.0.0.1:4010/v1 REASONING_API_KEY="$(cat "$AO_LLM_DIR/proxy.key")" REASONING_MODEL=openai/gpt-5.4-mini
export EMBED_MODEL=nvidia/nemotron-3.5-embed-1b                        # the .env default is retired and embeds 0 rows
