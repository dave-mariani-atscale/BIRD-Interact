#!/bin/bash
# Usage: build.sh <a|b> [budget] [tag]: one fenced headless CoModel build of sports_events in bird-models-cf<v>.
# Runbook: docs/cf-ab-runbook.md. Resume: RESUME=<session_id> RESUME_PROMPT=scripts/cf_ab/resume.md build.sh <v> 4 r1
set -u
v="${1:?a|b}"; budget="${2:-14}"; tag="${3:-build}"; o=$([ "$v" = a ] && echo b || echo a)
S="$(cd "$(dirname "$0")" && pwd)"; ADK="$(cd "$S/../.." && pwd)"
G="$HOME/go/src/github.com"; W="${CF_WORK:-$ADK/results/cf_tips_ab}"; B3="$HOME/.cache/bc3"
SH=$B3/contextflows-cf$v; SK=$B3/src-cmdx/.agents/skills/sml-model-memory
R=$G/diannewood/bird-models-cf$v; P="$HOME/.claude/projects/$(echo "$R" | tr '/.' '--')"
for x in $(env | grep -oE '^(CLAUDECODE|CLAUDE_CODE_[A-Z_]+|CLAUDE_EFFORT|AI_AGENT|SEMANTIC_LAYER_MCP_TOKEN|ATSCALE_[A-Z_]+)=' | tr -d =); do unset "$x"; done
export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0
export PATH="$B3/cmdx-venv/bin:$PATH"
mkdir -p "$W"
# Preflight: B8 step 3 needs Canary up with an agent LLM (runbook "Canary"). Fail here, not $9 into the build.
comodel --json canary doctor | jq -e '.status != "error"' > /dev/null || { comodel canary doctor; echo "FAIL: canary doctor"; exit 1; }
cat > "$W/fence_cf$v.sb" <<SB
(version 1)
(allow default)
(deny file-read* (subpath "$HOME/.claude/projects") (subpath "$HOME/.claude/plans") (subpath "$HOME/.claude/paste-cache") (subpath "$G/BIRD-Interact") (subpath "$G/AtScaleInc") (subpath "$G/diannewood") (subpath "$G/semanticdatalayer") (subpath "$B3/contextflows-cf$o"))
(allow file-read* (subpath "$R") (subpath "$P-sports-events"))
(allow file-read-metadata (literal "$HOME/.claude/projects") (literal "$G/diannewood"))
SB
MC=$B3/mcp_cf.json; umask 077
jq '{mcpServers:{"atscale-local":.mcpServers["atscale-local"]}}' "$HOME/.claude.json" > "$MC"; chmod 600 "$MC"
cd "$R/sports_events" || exit 1
prompt="$W/cf$v.$tag.prompt.md"
[ -n "${RESUME:-}" ] && prompt="${RESUME_PROMPT:?}" || { echo "/atscale-comodel:comodel build the semantic model for this project"; sed -e "s#@SH@#$SH#g" -e "s#@SK@#$SK#g" "$S/driver_cf.md"; } > "$prompt"
allow="$(jq -r '.permissions.allow | join(",")' .claude/settings.json)"
out="$W/cf$v.$tag"; start=$(date +%FT%T)
sandbox-exec -f "$W/fence_cf$v.sb" claude -p --model sonnet --output-format json --max-budget-usd "$budget" \
  --strict-mcp-config --mcp-config "$MC" --setting-sources project --settings .claude/settings.json \
  ${RESUME:+--resume "$RESUME"} --allowedTools="$allow" --plugin-dir "$B3/src-cmdx/plugins/atscale-comodel" --add-dir "$SH" --add-dir "$SK" \
  < "$prompt" > "$out.json" 2> "$out.stderr"
echo "cf$v $tag rc=$? start=$start end=$(date +%FT%T)" | tee -a "$W/times.txt"
jq -r '"\(.subtype) $\(.total_cost_usd) session=\(.session_id)"' "$out.json"
