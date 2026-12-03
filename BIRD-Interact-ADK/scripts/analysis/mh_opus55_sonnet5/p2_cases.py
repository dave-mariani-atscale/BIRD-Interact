"""Dump the AtScale-arm tasks where both models passed phase 1 but only Opus passed phase 2 (runs 2-3: warm memory, budget not binding)."""
import json, sys
out=open(sys.argv[1],"w")
def p2part(x):
    tr=x["tool_trajectory"]
    for i,t in enumerate(tr):
        if t.get("tool")=="submit_sql" and "Phase 1 correct" in str(t.get("result","")):
            return t, tr[i+1:]
for r in (1,2,3):
    o={x["task_id"]:x for x in json.load(open(f"results/mh_opus55_sonnet5_20261113_rep{r}_merged.json"))["results"]}
    s={x["task_id"]:x for x in json.load(open(f"results/mh_sonnet5_rule_rep{r}_merged.json"))["results"]}
    for k in sorted(o):
        if not(k in s and o[k]["phase1_passed"] and s[k]["phase1_passed"] and o[k]["phase2_passed"] and not s[k]["phase2_passed"]): continue
        po,to=p2part(o[k]); ps,ts=p2part(s[k])
        out.write(f"\n\n######## run {r} {k}\nFOLLOW-UP: {str(ps['result'])[:900]}\n")
        for name,p1,tr,x in (("OPUS",po,to,o[k]),("SONNET",ps,ts,s[k])):
            out.write(f"--- {name} (coins entering p2 {p1.get('budget_after')}, end {x.get('budget_remaining')})\n")
            for t in tr:
                a=t.get("args"); a=a if isinstance(a,str) else json.dumps(a)
                out.write(f"  [{t['tool']}] {a[:1500]}\n     => {str(t.get('result',''))[:300]}\n")
print("written")
