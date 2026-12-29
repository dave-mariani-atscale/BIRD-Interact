#!/bin/bash
# post.sh <arm> <last tag>: the $0 checks of step 6, side by side, printed in order
v=$1; tag=$2; W=results/cf$v; R=$HOME/go/src/github.com/diannewood/bird-models-cf$v; I=$HOME/.cache/bc3/inputs-cf$v; T=$(mktemp -d)
S=$(dirname "$0")
( scripts/cf_ab/audit_session.py cf$v $W/cf$v.$tag.json; echo "audit rc $?" ) > $T/2 2>&1 &
scripts/cf_ab/watch_build.py $v > $T/3 2>&1 &
python3 $S/levels.py $R > $T/4 2>&1 &
python3 $S/withheld.py $R $I > $T/5 2>&1 &
$S/cf8_import.py --check $R > $T/6 2>&1 &
wait
echo "== LOG"; tail -14 $W/$tag.log; for i in 2 3 4 5 6; do echo "== $i"; cut -c1-420 $T/$i; done
echo "== REPORT"; jq -r .result $W/cf$v.$tag.json
