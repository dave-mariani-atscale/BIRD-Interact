#!/bin/bash
# next.sh <arm> <database>: set up, start AO, then seed the inputs and run the probe side by side. Prints the pass lines.
set -o pipefail; v="${1:?arm}"; S="$(dirname "$0")"; W=results/cf$v; I=$HOME/.cache/bc3/inputs-cf$v; mkdir -p "$W"
"$S/scratch_setup.sh" "$v" "${2:?database}" | grep 'sheets at' || exit 1
[ -n "${AO_BUNDLE:-}" ] || "$S/ao_up.sh" "$v" 2>&1 | grep -vE 'alembic|INFO' | tail -12 | grep -E 'FAIL|READY|answers|store:' || exit 1
"$S/scratch_inputs.sh" "$v" > "$W/inputs.log" 2>&1 & a=$!
sleep 8; PROBE=1 "$S/scratch_build.sh" "$v" > "$W/probe.log" 2>&1 & b=$!
wait $a; echo "inputs rc $?"; wait $b; echo "probe rc $?"
grep -v '^/' "$W/inputs.log" | tail -18; echo "withheld: $(tr '\n' ' ' < "$I/withheld_ids.txt")"
[ -f "$I/ao_seed.log" ] && { echo "seed errors:"; grep -E '^[A-Za-z_.0-9]*(Error|Exception|UndefinedTable)' "$I/ao_seed.log" | cut -c1-110 | sort | uniq -c; }
cat "$W/probe.log"; jq -r .result "$W/cf$v.probe.json"
