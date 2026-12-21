#!/bin/bash
# Usage: scratch_setup.sh <arm>: creates diannewood/bird-models-cf<arm> holding catalog.yml only, and the sheet copy.
# The catalog names two Context Flows: sql-queries (no-log build on the AO bundle: structure), then bird (content).
# Sheets come from $CF_WORK/sheets/<arm>/{bird,modeling,sql-queries}. Inputs: scratch_inputs.sh. Build: scratch_build.sh.
set -euo pipefail
v="$1"; V=$(echo "$v" | tr a-z A-Z)
S="$(cd "$(dirname "$0")" && pwd)"; ADK="$(cd "$S/../.." && pwd)"
G="$HOME/go/src/github.com"; W="${CF_WORK:-$ADK/results/cf$v}"; B3="$HOME/.cache/bc3"
SH=$B3/contextflows-cf$v; IN=$B3/inputs-cf$v; R=$G/diannewood/bird-models-cf$v
[ -e "$R" ] && { echo "exists: $R"; exit 1; }
rm -rf "$SH"; mkdir -p "$SH" "$R"; cp -R "$W/sheets/$v/." "$SH/"
cat > "$R/catalog.yml" <<YML
unique_name: sports_events_catalog
object_type: catalog
label: sports_events
version: '1.10'
aggressive_agg_promotion: false
build_speculative_aggs: false
model_context:
  - source_type: contextflow
    source: $SH/sql-queries
    instruction: Step 1, structure. $IN/ao-bundle is Auto Ontology's reading of the sports_events warehouse, with no query log. Follow the sql-queries Context Flow as a no-log build - tables, keys, facts, dimensions and relationships.
  - source_type: contextflow
    source: $SH/bird
    instruction: Step 2, content. Follow the bird Context Flow on the structure from step 1, with the BIRD-Interact files in $IN/bird-interact-full, the brief $IN/brief/task_brief.json and the deleted ids in $IN/deleted_ids.txt (all read-only) - names, descriptions, metrics and calculations. Its never-read and never-publish rules cover the whole build. Name the semantic model Sports Events CF$V.
YML
# Designer scratch, profile samples (they hold personal names) and comodel init's .claude stay on disk, out of git.
printf 'design/\ncontext/profile/\n.claude/\n' > "$R/.gitignore"
cd "$R" && git init -q -b main && git add -A && git commit -qm "Catalog: inputs and instructions" && git log --oneline && git ls-files
