"""Phase-2 behaviour on the paired set (both models passed P1, same run), AtScale arm."""
import json, re, collections
def split(x):
    tr=x["tool_trajectory"]
    for i,t in enumerate(tr):
        if t.get("tool")=="submit_sql" and "Phase 1 correct" in str(t.get("result","")): return tr[:i+1], tr[i+1:]
ok=lambda t:"Phase 2 correct" in str(t.get("result",""))
for r in (1,2,3):
    O={x["task_id"]:x for x in json.load(open(f"results/mh_opus55_sonnet5_20261113_rep{r}_merged.json"))["results"]}
    S={x["task_id"]:x for x in json.load(open(f"results/mh_sonnet5_rule_rep{r}_merged.json"))["results"]}
    both=[k for k in O if k in S and O[k]["phase1_passed"] and S[k]["phase1_passed"]]
    print(f"\n== run {r}: {len(both)} paired tasks")
    for nm,D in (("Opus",O),("Sonnet",S)):
        st=collections.Counter(); p1c=0
        for k in both:
            a,b=split(D[k]); p1c+=sum(t.get("cost",0) for t in a)
            subs=[t for t in b if t["tool"]=="submit_sql"]; asked=any(t["tool"]=="ask_user" for t in b)
            st["asked"]+=asked; st["asked&pass"]+=asked and D[k]["phase2_passed"]
            st["noask&pass"]+=(not asked) and D[k]["phase2_passed"]
            if subs and not ok(subs[0]):
                st["1st wrong"]+=1; st["coins after 1st wrong>=3"]+=(subs[0].get("budget_after") or 0)>=3
                st["retried"]+=len(subs)>1; st["recovered"]+=D[k]["phase2_passed"]
            st["subs"]+=len(subs)
            st["round in 1st"]+=bool(subs) and bool(re.search(r"ROUND\(|numeric\(\d+, *\d\)",str(subs[0].get("args")),re.I))
            st["round in 1st&ok"]+=bool(subs) and bool(re.search(r"ROUND\(|numeric\(\d+, *\d\)",str(subs[0].get("args")),re.I)) and ok(subs[0])
            st["p2 secs"]+=D[k].get("phase2_elapsed_seconds") or 0
        n=len(both)
        print(f"  {nm:7} p1 coins {p1c/n:5.2f} | asked in p2 {st['asked']:3} (pass {st['asked&pass']}/{st['asked']}={100*st['asked&pass']/max(1,st['asked']):.0f}%), not asked pass {100*st['noask&pass']/max(1,n-st['asked']):.0f}%"
              f" | 1st wrong {st['1st wrong']:3}: coins>=3 left {st['coins after 1st wrong>=3']}, retried {st['retried']}, recovered {st['recovered']}"
              f" | ROUND in 1st submit {st['round in 1st']} (ok {st['round in 1st&ok']}) | p2 mean {st['p2 secs']/n:.0f}s")
