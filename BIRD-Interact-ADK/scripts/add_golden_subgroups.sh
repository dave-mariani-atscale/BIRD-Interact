#!/bin/bash
# Wrapper: get an engine token, then run add_golden_subgroups.py. Usage: scripts/add_golden_subgroups.sh [--dry-run]
source "$HOME/go/src/github.com/AtScaleInc/bird-atscale-models/utilities/_engine_api.sh"
engine_load_env; engine_token
exec python3 "$(dirname "$0")/add_golden_subgroups.py" "$@"
