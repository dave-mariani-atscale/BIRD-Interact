#!/bin/bash
# Usage: scratch_setup.sh <arm> <database> ["Model Name"]: creates diannewood/bird-models-cf<arm> holding catalog.yml only,
# and the sheet copy the build reads. One arm is one database and one build: letters and digits, e.g. 3solar.
# The catalog names two Context Flows: warehouse (structure, with the AO bundle), then bird (content).
# The sheets come from a commit of sml-contextflows, and the catalog pins that commit. SHEETS_REF: default bird-contextflow.
# Next: ao_up.sh, scratch_inputs.sh, scratch_build.sh, each with <arm>.
set -euo pipefail
v="${1:?arm}"; DB="${2:?database}"; ARM_NEW=1; . "$(dirname "$0")/arm.sh"
MODEL="${3:-$(echo "$DB" | tr _ ' ' | awk '{for(i=1;i<=NF;i++)$i=toupper(substr($i,1,1)) substr($i,2)}1') CF$(echo "$v" | tr a-z A-Z)}"
[ -f "$D/$DB/${DB}_kb.jsonl" ] || { echo "FAIL: no BIRD database '$DB' in $D"; exit 1; }
[[ "$MODEL" =~ ^[A-Za-z0-9\ ]+$ ]] || { echo "FAIL: model name '$MODEL' must be letters, digits and spaces"; exit 1; }
[ -e "$R" ] && { echo "exists: $R"; exit 1; }
C=$G/semanticdatalayer/sml-contextflows; REF="${SHEETS_REF:-bird-contextflow}"
SHA="$(git -C "$C" rev-parse --short=7 "$REF^{commit}")"
# The catalog's links must open for whoever reads the model: the commit has to be on GitHub.
git -C "$C" fetch -q origin; [ -n "$(git -C "$C" branch -r --contains "$SHA")" ] || { echo "FAIL: sheet commit $SHA is not pushed"; exit 1; }
[ -d "$SH" ] && chmod -R u+w "$SH"; rm -rf "$SH"; mkdir -p "$SH"
# Only what a build reads: TESTING.md and the fixtures tell of earlier builds.
git -C "$C" archive "$SHA" warehouse/README.md warehouse/parity-check.md bird/README.md bird/bird-brief.md bird/bird-leakage.md modeling examples | tar -x -C "$SH"
mkdir -p "$R"   # last, so that a failed copy of the sheets leaves no half-made arm
U=https://github.com/semanticdatalayer/sml-contextflows
cat > "$R/catalog.yml" <<YML
unique_name: ${DB}_catalog
object_type: catalog
label: $DB
version: '1.10'
aggressive_agg_promotion: false
build_speculative_aggs: false
model_context:
  - source_type: warehouse
    source: bird_$DB/$DB/public
    instruction: The existing AtScale connection, database and schema the model reads. Start with comodel init . --schema public --database $DB --connection bird_$DB, which keeps this file.
  - source_type: contextflow
    source: $U/warehouse#$SHA
    instruction: Step 1, structure. Follow the warehouse Context Flow for the $DB warehouse, which has no query log - tables, keys, facts, dimensions and relationships. The AO bundle is $IN/ao-bundle (read-only).
  - source_type: contextflow
    source: $U/bird#$SHA
    instruction: Step 2, content. Follow the bird Context Flow on the structure from step 1, with the BIRD-Interact files in $IN/bird-interact-full, the brief $IN/brief/task_brief.json, the deleted ids in $IN/deleted_ids.txt and the withheld ids in $IN/withheld_ids.txt (all read-only) - names, descriptions, metrics and calculations. The brief already passed the firewall - copy it to brief/task_brief.json and never run bird-brief.md (its input is not here). Its never-read and never-publish rules cover the whole build. Finish with bird B8 steps 1 to 7, warehouse W8 parity and coverage included, and record each result in the model notes. Name the semantic model $MODEL.
YML
# Designer scratch, profile samples and comodel init's .claude stay on disk, out of git.
printf 'design/\ncontext/profile/\n.claude/\n' > "$R/.gitignore"
cd "$R" && git init -q -b main && git add -A && git commit -qm "Catalog: inputs and instructions" && git log --oneline && git ls-files
cat <<TXT
$MODEL: database $DB, sheets at $SHA. To score it later, add to config/environment_backends.yaml:
  atscale_cf$v:
    <<: *atscale
    domains:
      $DB:
        catalog: atscale_catalogs
        schema: bird_models_cf$v
        table: $MODEL
TXT
