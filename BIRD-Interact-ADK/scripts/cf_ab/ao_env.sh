# Source this: the environment the Auto Ontology seed needs for database $DB. Reads secrets at run time; holds none.
# Models and endpoints (REASONING_*, NON_REASONING_*, EMBED_*) are AO's own .env: change them there, never here.
AO="${AO_HOME:-$HOME/go/src/github.com/NVIDIA/auto-ontology}"
export POSTGRES_DATABASE="${AO_STORE_DB:-ao_bird_cf_${DB:?}}"   # AO's own store, one per database, on the ao-postgres container (:5434)
export CONNECTION_STRINGS="$(grep -m1 '^CONNECTION_STRINGS=' "$AO/.env" | cut -d= -f2- | cut -d, -f1 | sed -E "s#/[^/]+\$#/$DB#")"
ao_val() { grep -m1 "^$1=" "$AO/.env" | cut -d= -f2-; }
