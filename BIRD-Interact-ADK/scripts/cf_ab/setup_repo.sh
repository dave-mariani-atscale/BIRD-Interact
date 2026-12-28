#!/bin/bash
# Usage: setup_repo.sh <arm>: creates bird-models-cf<v> (sports_events only) from the CMDX project setup (0ed0beb).
set -euo pipefail
v="$1"; V=$(echo "$v" | tr a-z A-Z)
S="$(cd "$(dirname "$0")" && pwd)"; ADK="$(cd "$S/../.." && pwd)"
G="$HOME/go/src/github.com"; W="${CF_WORK:-$ADK/results/cf_tips_ab}"; B3="$HOME/.cache/bc3"
D=$G/BIRD-Interact/bird_interact_agent/data/bird-interact-full/sports_events
SH=$B3/contextflows-cf$v; SK=$B3/src-cmdx/.agents/skills/sml-model-memory
R=$G/diannewood/bird-models-cf$v; P=$R/sports_events
[ -e "$R" ] && { echo "exists: $R"; exit 1; }
rm -rf "$SH"; mkdir -p "$SH"; cp -R "$W/sheets/$V/." "$SH/"
mkdir -p "$R"; git -C "$G/diannewood/bird-models-cmdx" archive 0ed0beb .gitignore sports_events | tar -x -C "$R"
rm -rf "$P/context/docs"
mkdir -p "$P/inputs/bird-interact-full/sports_events" "$P/inputs/ao-bundle" "$P/brief"
cp "$D"/sports_events_{kb.jsonl,column_meaning_base.json,schema.txt} "$P/inputs/bird-interact-full/sports_events/"
cp "$W/inputs/deleted_ids.txt" "$P/inputs/deleted_ids.txt"
cp "$W/inputs/brief/task_brief.json" "$P/brief/"
cp "$W/ao_bundle_samples/"*.yaml "$P/inputs/ao-bundle/"
# B8 step 7 runs the deploy-time A10 gate inside the build (runbook "A10").
mkdir -p "$P/tools"; cp "$G/diannewood/bird-models-v12/utilities/masked_threshold_gate.py" "$P/tools/"
sed -i '' "s/^model_unique_name: .*/model_unique_name: Sports Events CF$V/" "$P/build.yaml"
cat >> "$P/catalog.yml" <<YML
model_context:
  - source_type: contextflow
    source: $SH/bird
    instruction: Build a model of the sports_events database from the BIRD-Interact files in inputs/bird-interact-full (read-only), with the AO bundle in inputs/ao-bundle; follow the bird Context Flow.
YML
sed -i '' -e 's#read the files in `context/docs/`,#read the Context Flow sheet and the inputs it names (paths in the request),#' \
  -e 's/at most 15 tool calls/at most 20 tool calls/' \
  -e 's/^tools: Read, Write, Grep, Glob$/tools: Read, Write, Grep, Glob, mcp__atscale-local__run_warehouse_query/' "$P/.claude/agents/designer.md"
# MCP tools, comodel login read, canary draft publish/remove only, shasum for B7 pins (12-19 builds).
jq --arg sh "Read(/$SH/**)" --arg sk "Read(/$SK/**)" --arg cm "Read(/$HOME/.comodel/**)" '.permissions.allow += [$sh, $sk, "Bash(python3:*)",
    "mcp__atscale-local__*", $cm, "Bash(comodel canary publish-draft:*)", "Bash(comodel --json canary publish-draft:*)",
    "Bash(comodel canary remove-draft:*)", "Bash(comodel --json canary remove-draft:*)", "Bash(shasum:*)"]
  | .permissions.deny -= ["Bash(comodel canary:*)", "Bash(comodel --json canary:*)"]
  | .permissions.deny += ["mcp__atscale-local__memory_search_queries", "mcp__atscale-local__memory_search_notes",
    "mcp__atscale-local__memory_save_query", "mcp__atscale-local__memory_save_note"]' \
  "$P/.claude/settings.json" > "$P/.claude/settings.tmp" && mv "$P/.claude/settings.tmp" "$P/.claude/settings.json"
cd "$R" && git init -q -b main && git add -A && git commit -qm "Project setup" && git log --oneline
