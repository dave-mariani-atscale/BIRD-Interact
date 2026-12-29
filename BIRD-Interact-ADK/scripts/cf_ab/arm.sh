# Source this with $v set to the arm: the paths and names of one catalog-only build. The database and the model name come
# from catalog.yml as scratch_setup.sh committed it (the build moves the model's entry into its model file), so no other
# script or prompt names a database.
[[ "$v" =~ ^[a-z0-9]+$ ]] || { echo "FAIL: arm '$v' must be lower-case letters and digits only"; exit 1; }
S="${S:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"; ADK="$(cd "$S/../.." && pwd)"; G="$HOME/go/src/github.com"; B3="$HOME/.cache/bc3"
R=$G/diannewood/bird-models-cf$v; SH=$B3/contextflows-cf$v; IN=$B3/inputs-cf$v; HD=$B3/harness-cf$v
D=$G/BIRD-Interact/bird_interact_agent/data/bird-interact-full
py_block() { awk '/^```python/{f=1;next} /^```/{if(f)exit} f' "$1"; }   # the script inside a sheet file: its first ```python block
if [ -z "${ARM_NEW:-}" ]; then
  [ -f "$R/catalog.yml" ] || { echo "FAIL: no $R/catalog.yml (scratch_setup.sh)"; exit 1; }
  CAT0="$(git -C "$R" show "$(git -C "$R" rev-list --max-parents=0 HEAD)":catalog.yml)"
  DB="$(sed -n 's/^label: *//p' <<< "$CAT0")"; MODEL="$(sed -n 's/.*Name the semantic model \(.*\)\.$/\1/p' <<< "$CAT0")"
  [ -f "$D/$DB/${DB}_kb.jsonl" ] || { echo "FAIL: '$DB' (label in $R/catalog.yml) is no BIRD database"; exit 1; }
  [ -n "$MODEL" ] || { echo "FAIL: $R/catalog.yml does not name the semantic model"; exit 1; }
fi
