#!/bin/bash
# Usage: scratch_inputs.sh <arm>: writes fresh build inputs to ~/.cache/bc3/inputs-cf<arm> (outside the SML repo).
#   BIRD files (schema, KB, column meanings; never the task file), the brief and deleted ids (bird-brief.md, the
#   sheet's own script), and a no-log AO bundle seeded now from the warehouse.
# The AO seed needs Auto Ontology up: run ao_up.sh first (last line AO READY). Its settings come from ao_env.sh.
#   It costs LLM calls.
# AO_BUNDLE=<dir>: copy an existing bundle instead of seeding. AO_MEANINGS=0: seed from the warehouse alone,
#   without the BIRD column meanings.
set -euo pipefail
v="${1:?arm}"; . "$(dirname "$0")/arm.sh"
T=$(mktemp -d); [ -n "${AO_BUNDLE:-}" ] || . "$S/ao_env.sh"   # the seed's environment (ao_up.sh starts the services)
[ -d "$IN" ] && chmod -R u+w "$IN"; rm -rf "$IN"; mkdir -p "$IN/bird-interact-full/$DB" "$IN/brief" "$IN/ao-bundle"
cp "$D/$DB/$DB"_{kb.jsonl,column_meaning_base.json,schema.txt} "$IN/bird-interact-full/$DB/"
awk '/^```python/{f=1;next} /^```/{if(f)exit} f' "$SH/bird/bird-brief.md" > "$T/bird_brief.py"
python3 -I "$T/bird_brief.py" --db $DB --data "$D/bird_interact_data.jsonl" --out "$IN/brief/task_brief.json" | tee "$T/fw.txt"
grep -q 'FIREWALL PASS' "$T/fw.txt" || { echo "FAIL: brief firewall"; exit 1; }
python3 -I "$T/bird_brief.py" --db $DB --data "$D/bird_interact_data.jsonl" --deleted-ids > "$IN/deleted_ids.txt"
python3 -I "$T/bird_brief.py" --db $DB --data "$D/bird_interact_data.jsonl" --withheld-ids --kb "$D/$DB/${DB}_kb.jsonl" > "$IN/withheld_ids.txt"
if [ -n "${AO_BUNDLE:-}" ]; then cp "$AO_BUNDLE"/*.yaml "$IN/ao-bundle/"; echo "AO bundle copied from $AO_BUNDLE"
else
  m=(--column-meanings "$IN/bird-interact-full/$DB/${DB}_column_meaning_base.json"); [ "${AO_MEANINGS:-1}" = 0 ] && m=()
  # Reranker down: point AO at a closed local port, so its call fails at once and AO takes its first candidate term.
  rr="$(ao_rerank)"; [ "$rr" = up ] || export RERANK_ENDPOINT=http://127.0.0.1:9/v1/rerank; echo "rerank: $rr"
  (cd "$AO" && .venv/bin/python "$S/ao_seed.py" --no-log --schema public "${m[@]}" --keep-samples --reset --out "$IN/ao-bundle") 2>&1 | tee "$IN/ao_seed.log" | tail -5
  echo "rerank: $([ "$rr" = up ] && echo up || echo skipped)" >> "$IN/ao-bundle/bundle.yaml"
fi
for want in "database: $DB" "schema: public"; do grep -qx "$want" "$IN/ao-bundle/bundle.yaml" || { echo "FAIL: bundle is not '$want'"; exit 1; }; done
grep -q '^log_rows: 0$' "$IN/ao-bundle/bundle.yaml" || { echo "FAIL: bundle is not a no-log bundle"; exit 1; }
python3 "$S/bundle_check.py" "$IN/ao-bundle" || exit 1
grep -E '^(date|rerank|ao_commit|ao_uncommitted_changes|embedded_rows|column_meanings_stamped|dropped_structured_calls):' "$IN/ao-bundle/bundle.yaml"
chmod -R a-w "$IN"; rm -rf "$T"; find "$IN" -type f | sort
