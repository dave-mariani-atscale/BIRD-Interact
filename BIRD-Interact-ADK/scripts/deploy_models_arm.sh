#!/usr/bin/env bash
# Deploy one arm repo of the 2026-10-05 labor three-arm comparison (results/arms_lca/), then check it.
# Parametrized copy of deploy_models_b2.sh, itself a copy of deploy_models_v12.sh: same pre-flight, validate, A8/A10 gates (run from the v12
# repo's utilities/, which accept any model folder) and deploy; the post-deploy check is a
# list_models on :3004 because the B2 catalog is in no benchmark backend yet.
#
# Same three non-guessable facts as scripts/deploy_models.sh (read its header).
#
# NODE_OPTIONS preloads scripts/sml_fetch_retry.cjs (E-23: the deploy POST reuses a
# keep-alive socket the API has already closed; one retry on a fresh socket fixes it).
#
# Usage: scripts/deploy_models_arm.sh <srv|dg|b2> "<model name>"   (publishes the whole bird_models_<arm>
# catalog; the dev engine restarts for about a minute.)
set -euo pipefail

ADK_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ARM="${1:?usage: deploy_models_arm.sh <srv|dg|b2> \"<model name>\"}"
MODEL_NAME="${2:?usage: deploy_models_arm.sh <srv|dg|b2> \"<model name>\"}"
MODELS_DIR="$HOME/go/src/github.com/diannewood/bird-models-$ARM"
# comodel arm (plans/comodel-bird-eval in AtScaleInc/mcp) lives in an AtScaleInc worktree.
[ "$ARM" = comodel ] && MODELS_DIR="$HOME/go/src/github.com/AtScaleInc/bird-atscale-models-comodel"
[ "$ARM" = comodel_kb ] && MODELS_DIR="$HOME/go/src/github.com/AtScaleInc/bird-atscale-models-comodel-kb"
V12_UTIL="$HOME/go/src/github.com/diannewood/bird-models-v12/utilities"
CATALOG="bird_models_$ARM"
# cfa/cfb (results/cf_tips_ab) keep catalog.yml in a project subfolder: SML_SUBDIR=sports_events.
SML_DIR="${SML_SUBDIR:-.}"

[ -d "$MODELS_DIR" ] || { echo "FAIL: arm models repo not found at $MODELS_DIR"; exit 1; }

# Read only the one variable we need. Never `source` the .env - it holds other
# services' keys, and a value containing shell metacharacters gets executed.
TOKEN="$(grep -m1 '^SEMANTIC_LAYER_MCP_TOKEN=' "$ADK_DIR/.env" | cut -d= -f2-)"
[ ${#TOKEN} -eq 64 ] || { echo "FAIL: expected a 64-char user-scoped API token, got ${#TOKEN} chars"; exit 1; }

# A stale exported token overrides the .env one and 401s every MCP call, which
# looks exactly like E-14 (A-71, labor_certification 2026-09-27).
unset SEMANTIC_LAYER_MCP_TOKEN || true

cd "$MODELS_DIR"

echo "=== pre-flight: everything committed and pushed? ==="
if [ -n "$(git status --porcelain)" ]; then
  echo "FAIL: uncommitted changes in $MODELS_DIR."
  echo "      sml-cli deploys what the REMOTE has, so these would be silently left out."
  git status --short
  exit 1
fi
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
git fetch -q origin "$BRANCH"
if [ "$(git rev-parse HEAD)" != "$(git rev-parse "origin/$BRANCH")" ]; then
  echo "FAIL: local $BRANCH differs from origin/$BRANCH. Push first, or you will deploy the old model."
  exit 1
fi
echo "  OK - $BRANCH matches origin at $(git rev-parse --short HEAD)"

echo
echo "=== validate (run from the repo ROOT: catalog.yml lives here) ==="
sml-cli validate "$SML_DIR" 2>&1 | tail -3

echo
# A catalog-only cf build has one model at the repo root; every other arm has one folder per database.
MODEL_DIRS=(*/); [ -f brief/task_brief.json ] && MODEL_DIRS=(./)
db_of() { if [ "$1" = ./ ]; then sed -n 's/^label: *//p' catalog.yml; else echo "${1%/}"; fi; }
echo "=== A8 question-leakage gate, per model ==="
A8_FAILED=0
for m in "${MODEL_DIRS[@]}"; do
  brief="${m}brief/task_brief.json"
  [ -f "$brief" ] || continue
  allow="${m}generator/leakage_allow.json"
  if [ -f "$allow" ]; then
    out="$(python3 "$V12_UTIL/question_leakage_gate.py" --model-dir "${m%/}" \
            --brief "$brief" --allow "$allow" 2>&1)" && rc=0 || rc=$?
  else
    out="$(python3 "$V12_UTIL/question_leakage_gate.py" --model-dir "${m%/}" \
            --brief "$brief" 2>&1)" && rc=0 || rc=$?
  fi
  printf '  %-34s %s\n' "$(db_of "$m")" "$(printf '%s\n' "$out" | tail -1)"
  [ "$rc" -eq 0 ] || A8_FAILED=1
done
[ "$A8_FAILED" -eq 0 ] || { echo "FAIL: a published description quotes a task question - fix before deploying."; exit 1; }

echo
echo "=== A10 masked-threshold gate, per model ==="
A10_FAILED=0
A10=("$V12_UTIL/masked_threshold_gate.py")
# A catalog-only cf build may quote open KB entries that name a withheld one (bird B5): same gate, those quotes left out.
WITHHELD="$HOME/.cache/bc3/inputs-$ARM/withheld_ids.txt"
[ -f "$WITHHELD" ] && A10=("$ADK_DIR/scripts/cf_ab/a10_gate.py" "$V12_UTIL" "$WITHHELD")
for m in "${MODEL_DIRS[@]}"; do
  brief="${m}brief/task_brief.json"
  db="$(db_of "$m")"; kb="$ADK_DIR/bird-interact-full/$db/${db}_kb.jsonl"
  [ -f "$brief" ] || continue
  census="${TASK_CENSUS:-$ADK_DIR/results/bird_full_run_2026-09-06_atscale_n3/docs/census_rev4_final.json}"
  CENSUS_ARG=()
  [ -f "$census" ] && CENSUS_ARG=(--census "$census")
  if [ ! -f "$kb" ]; then
    echo "  ${m%/}: no KB at $kb - running with the NUMBER detector OFF"
    out="$(python3 "${A10[@]}" --model-dir "${m%/}" \
            --brief "$brief" ${CENSUS_ARG+"${CENSUS_ARG[@]}"} 2>&1)" && rc=0 || rc=$?
  else
    out="$(python3 "${A10[@]}" --model-dir "${m%/}" \
            --brief "$brief" --kb "$kb" ${CENSUS_ARG+"${CENSUS_ARG[@]}"} 2>&1)" && rc=0 || rc=$?
  fi
  printf '%s\n' "$out" | grep -vE "^\s*\[ok\]" | grep -vE "^\s*$" || true
  [ "$rc" -eq 0 ] || A10_FAILED=1
done
# SKIP_A10=1: deploy anyway; only for a run that excludes every task the gate names (cf_tips_ab 12-19 drops sports_events_11).
[ "$A10_FAILED" -eq 0 ] || [ -n "${SKIP_A10:-}" ] || { echo "FAIL: a masked threshold is published - fix before deploying."; exit 1; }
[ "$A10_FAILED" -eq 0 ] || echo "WARNING: A10 failed, deploying under SKIP_A10 - exclude the named tasks from runs."

echo
echo "=== deploy to $CATALOG ==="
NODE_OPTIONS="--require $ADK_DIR/scripts/sml_fetch_retry.cjs" \
ATSCALE_API_URL=http://local.atscaleinternal.com:3001 \
ATSCALE_API_TOKEN="$TOKEN" \
  sml-cli atscale-deploy "$SML_DIR" --catalog-name="$CATALOG" 2>&1 | tail -8

echo
echo "=== post-deploy gate (wait first: atscale-deploy can kill the engine AFTER reporting success, E-14) ==="
python3 -c "import time; time.sleep(120)"
export ARM_MCP_URL="${ARM_MCP_URL:-http://localhost:3003/mcp}"  # 2026-12-17: :3004 not running; build compare v3 checks :3003
MCP_PY="$HOME/go/src/github.com/AtScaleInc/mcp-b2-arm/.venv/bin/python"
MCP_CALL="$HOME/go/src/github.com/AtScaleInc/mcp/plans/sml-reference-model-arms/tools/mcp_call.py"
out="$("$MCP_PY" "$MCP_CALL" list_models "{\"catalog\": \"atscale_catalogs\", \"schema\": \"$CATALOG\", \"force_refresh\": true}" 2>&1)" || true
printf '%s\n' "$out" | head -20
n="$(printf '%s\n' "$out" | grep -c "$MODEL_NAME" || true)"
[ "$n" -ge 1 ] || { echo "FAIL: list_models on $CATALOG does not return $MODEL_NAME"; exit 1; }
echo "POST-DEPLOY CHECK PASSED ($CATALOG answers list_models)"
