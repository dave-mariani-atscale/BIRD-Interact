#!/bin/bash
# Usage: scratch_build.sh <arm> [budget] [tag]: one fenced headless CoModel build in bird-models-cf<arm>, which starts
# as catalog.yml only (scratch_setup.sh), from the inputs of scratch_inputs.sh. Nothing of the harness is in the repo.
# Isolation check (Haiku, no build): PROBE=1 scratch_build.sh <arm>. Resume: RESUME=<session_id> scratch_build.sh <arm> 4 r1
set -u
v="${1:?arm}"; budget="${2:-30}"; tag="${3:-build}"
. "$(dirname "$0")/arm.sh"
W="${CF_WORK:-$ADK/results/cf$v}"; SK=$HD/sml-model-memory   # SK: a copy without its BIRD parts (readable.py)
P="$HOME/.claude/projects/$(echo "$R" | tr '/.' '--')"
[ -n "${PROBE:-}" ] || { [ -f "$IN/ao-bundle/bundle.yaml" ] && [ -f "$IN/withheld_ids.txt" ]; } || { echo "FAIL: no inputs in $IN (scratch_inputs.sh)"; exit 1; }
for x in $(env | grep -oE '^(CLAUDECODE|CLAUDE_CODE_[A-Z_]+|CLAUDE_EFFORT|AI_AGENT|SEMANTIC_LAYER_MCP_TOKEN|ATSCALE_[A-Z_]+)=' | tr -d =); do unset "$x"; done
export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0
# No automatic summary (it cost $3.65 after the designer's last file in cf4fake; the context window is 1M). A 1 h cache for the
# subagents: the designer thinks for longer than the default 5 minutes, and its whole context was then stored again.
export DISABLE_AUTO_COMPACT=1 CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL=1h
export PATH="$B3/cmdx-venv/bin:$PATH"
mkdir -p "$W" "$HD"
comodel --json canary doctor | jq -e '.status != "error"' > /dev/null || { comodel canary doctor; echo "FAIL: canary doctor"; exit 1; }
# Harness, outside the repo and outside the fenced trees: permissions, subagents, the split script, the A10 gate.
cp "$S/split_sml.py" "$S/agents.json" "$S/a10_gate.py" "$S/drop_sml.py" "$HD/"
# The leakage and parity checks are the sheets' own scripts, at the commit the build reads.
py_block "$SH/bird/bird-leakage.md" > "$HD/leak_gate.py"; py_block "$SH/warehouse/parity-check.md" > "$HD/parity_gate.py"
for x in leak_gate parity_gate; do [ -s "$HD/$x.py" ] || { echo "FAIL: no $x.py in the sheets at $SH (a commit before 12-23?)"; exit 1; }; done
# Free check before any spend: everything the build may read is clean of other models and of paths the audit reports.
python3 "$S/readable.py" "$v" "$B3/src-cmdx/.agents/skills/sml-model-memory" "$G/diannewood/bird-models-v12/utilities/masked_threshold_gate.py" \
  "$SH" "$HD" "$D" || { echo "FAIL: a readable file is not clean"; exit 1; }
sed -e "s#@SH@#$SH#g" -e "s#@SK@#$SK#g" -e "s#@HD@#$HD#g" -e "s#@IN@#$IN#g" -e "s#@HOME@#$HOME#g" "$S/settings_scratch.json" > "$HD/settings.json"
cat > "$W/fence_cf$v.sb" <<SB
(version 1)
(allow default)
(deny file-read* (subpath "$HOME/.claude/projects") (subpath "$HOME/.claude/plans") (subpath "$HOME/.claude/paste-cache") (subpath "$G/BIRD-Interact") (subpath "$G/AtScaleInc") (subpath "$G/diannewood") (subpath "$G/semanticdatalayer") (subpath "$G/NVIDIA") (regex #"^$B3/(contextflows|inputs|harness)-") (subpath "$B3/src-cmdx") (literal "$B3/bird_reader.pw") (literal "$HOME/.claude/CLAUDE.md"))
(allow file-read* (subpath "$R") (subpath "$P") (subpath "$SH") (subpath "$IN") (subpath "$HD") (subpath "$B3/src-cmdx/plugins/atscale-comodel"))
(allow file-read-metadata (literal "$HOME/.claude/projects") (literal "$G/diannewood"))
SB
MC=$B3/mcp_cf.json; umask 077
jq '{mcpServers:{"atscale-local":.mcpServers["atscale-local"]}}' "$HOME/.claude.json" > "$MC"; chmod 600 "$MC"
cd "$R" || exit 1
prompt="$W/cf$v.$tag.prompt.md"; model=sonnet
if [ -n "${PROBE:-}" ]; then prompt="$S/probe.md"; model=haiku; budget=0.25; tag=probe
elif [ -n "${RESUME:-}" ]; then sed -e "s#@HD@#$HD#g" -e "s#@IN@#$IN#g" -e "s#@DB@#$DB#g" "${RESUME_PROMPT:-$S/resume_scratch.md}" > "$prompt"
else { echo "/atscale-comodel:comodel build the semantic model for this project"
       sed -e "s#@SH@#$SH#g" -e "s#@SK@#$SK#g" -e "s#@HD@#$HD#g" -e "s#@IN@#$IN#g" -e "s#@DB@#$DB#g" "$S/driver_scratch.md"; } > "$prompt"; fi
allow="$(jq -r '.permissions.allow | join(",")' "$HD/settings.json")"; deny="$(jq -r '.permissions.deny | join(",")' "$HD/settings.json")"
out="$W/cf$v.$tag"; start=$(date +%FT%T)
sandbox-exec -f "$W/fence_cf$v.sb" claude -p --model "$model" --output-format json --max-budget-usd "$budget" \
  --strict-mcp-config --mcp-config "$MC" --setting-sources project --settings "$HD/settings.json" --agents "$HD/agents.json" \
  ${RESUME:+--resume "$RESUME"} --allowedTools="$allow" --disallowedTools="$deny" --plugin-dir "$B3/src-cmdx/plugins/atscale-comodel" \
  --add-dir "$SH" --add-dir "$SK" --add-dir "$IN" --add-dir "$HD" \
  < "$prompt" > "$out.json" 2> "$out.stderr"
echo "cf$v $tag rc=$? start=$start end=$(date +%FT%T)" | tee -a "$W/times.txt"
jq -r '"\(.subtype) $\(.total_cost_usd) session=\(.session_id)"' "$out.json"
[ -n "${PROBE:-}" ] && exit 0
# The gates again, by the harness: the result does not rest on the build's own report.
KB="$IN/bird-interact-full/$DB/${DB}_kb.jsonl"; rc=0
python3 "$HD/a10_gate.py" "$HD" "$IN/withheld_ids.txt" --model-dir "$R" --brief "$R/brief/task_brief.json" --kb "$KB" || rc=1
python3 "$HD/leak_gate.py" --model-dir "$R" --kb "$KB" --withheld "$IN/withheld_ids.txt" > "$out.leak.txt" || rc=1
cat "$out.leak.txt"; n=$(grep -c UNCHECKED "$out.leak.txt")
python3 "$HD/parity_gate.py" "$R" || rc=1
[ $rc = 0 ] && echo "GATES PASS$([ "$n" = 0 ] || echo ", $n withheld cutoff(s) UNCHECKED: read them by hand")" || { echo "GATES FAIL"; exit 1; }
