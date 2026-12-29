#!/bin/bash
# Usage: scratch_setup.sh <arm> <database>: creates diannewood/bird-models-cf<arm> holding catalog.yml only, and the sheet
# copy the build reads. One arm is one database and one build: letters and digits, e.g. 8arch.
# The catalog is cut from the single repo's, bird-models-cf8/catalog.yml: its Context Flow group and this model's entry, which
# names the model. The sheets are the commit of sml-contextflows that the group pins. To move to another commit, edit the group there.
# Next: ao_up.sh, scratch_inputs.sh, scratch_build.sh, each with <arm>.
set -euo pipefail
v="${1:?arm}"; DB="${2:?database}"; ARM_NEW=1; . "$(dirname "$0")/arm.sh"
[ -f "$D/$DB/${DB}_kb.jsonl" ] || { echo "FAIL: no BIRD database '$DB' in $D"; exit 1; }
[ -e "$R" ] && { echo "exists: $R"; exit 1; }
C=$G/semanticdatalayer/sml-contextflows; CAT="$("$S/cf8_import.py" --cut "$DB" "$v")"   # fails when the model is built or the entry names another arm's inputs
MODEL="$(sed -n 's/.*Name the semantic model \(.*\)\.$/\1/p' <<< "$CAT")"; SHA="$(sed -n 's/.*contextflows\/bird#//p' <<< "$CAT")"
# The catalog's links must open for whoever reads the model: the commit has to be on GitHub.
git -C "$C" fetch -q origin; [ -n "$(git -C "$C" branch -r --contains "$SHA")" ] || { echo "FAIL: sheet commit $SHA is not pushed"; exit 1; }
[ -d "$SH" ] && chmod -R u+w "$SH"; rm -rf "$SH"; mkdir -p "$SH"
# Only what a build reads: TESTING.md and the fixtures tell of earlier builds.
git -C "$C" archive "$SHA" warehouse/README.md warehouse/parity-check.md bird/README.md bird/bird-brief.md bird/bird-leakage.md modeling examples | tar -x -C "$SH"
mkdir -p "$R"   # last, so that a failed copy of the sheets leaves no half-made arm
printf '%s\n' "$CAT" > "$R/catalog.yml"
# Designer scratch, profile samples and comodel init's .claude stay on disk, out of git.
printf 'design/\ncontext/profile/\n.claude/\n' > "$R/.gitignore"
cd "$R" && git init -q -b main && git add -A && git commit -qm "Catalog: inputs and instructions" && git log --oneline && git ls-files
echo "$MODEL: database $DB, sheets at $SHA"
