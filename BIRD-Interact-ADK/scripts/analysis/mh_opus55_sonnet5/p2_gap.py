"""Why Opus 5.5 beats Sonnet 5 on phase 2 (modified harness). Decomposes P2 = P1 x conversion and classifies every P1-pass task's phase 2."""
import json, glob, statistics as st, collections, sys
ARMS = {
 "Opus ATS":   [f"results/mh_opus55_sonnet5_20261113_rep{r}_merged.json" for r in (1,2,3)],
 "Sonnet ATS": [f"results/mh_sonnet5_rule_rep{r}_merged.json" for r in (1,2,3)],
 "Opus raw":   [f"results/mh_opus55_raw_20261113_rep{r}_merged.json" for r in (1,2,3)],
 "Sonnet raw": ["results/full0908_raw_run01_repaired.json", glob.glob("results/full0908_raw_run02_2*.json")[0], glob.glob("results/full0908_raw_run03_2*.json")[0]],
}
def phases(r):
    """split trajectory into phase-1 and phase-2 lists at the passing phase-1 submit"""
    tr = r.get("tool_trajectory") or []
    for i,t in enumerate(tr):
        if t.get("tool")=="submit_sql" and "Phase 1 correct" in str(t.get("result","")): return tr[:i+1], tr[i+1:], t.get("budget_after")
    return tr, None, None
def classify(r, p2, b_in):
    if r.get("phase2_passed"): return "pass"
    subs=[t for t in p2 if t.get("tool")=="submit_sql"]
    end=r.get("budget_remaining")
    if not subs:
        return "no submit: <3 coins entering" if (b_in or 0)<3 else ("no submit: spent out exploring" if end is not None and end<3 else "no submit: stopped w/ coins")
    return "wrong, budget exhausted" if end is not None and end<3 else "wrong, stopped w/ coins"
out={}
for arm,files in ARMS.items():
    agg=collections.defaultdict(list)
    for f in files:
        R=[x for x in json.load(open(f))["results"] if x.get("category","Query")=="Query"]
        assert len(R)==410,(f,len(R))
        p1=[x for x in R if x.get("phase1_passed")]
        cls=collections.Counter(); bin_=[]; p1cost=[]; wrong1=[]; asks1=[]; asks2=[]; q2=[]; subs2=[]; first2=[]; tested=[]; p1asks0=0
        for x in p1:
            a,b,bi=phases(x); 
            if b is None: b=[]
            cls[classify(x,b,bi)]+=1
            bin_.append(bi or 0); p1cost.append(sum(t.get("cost",0) for t in a))
            wrong1.append(sum(1 for t in a if t.get("tool")=="submit_sql" and "Phase 1 correct" not in str(t.get("result",""))))
            asks1.append(sum(1 for t in a if t.get("tool")=="ask_user")); asks2.append(sum(1 for t in b if t.get("tool")=="ask_user"))
            q2.append(sum(1 for t in b if t.get("tool") in ("run_query","execute_sql")))
            s=[t for t in b if t.get("tool")=="submit_sql"]; subs2.append(len(s))
            if s: first2.append("Phase 2 correct" in str(s[0].get("result","")))
            if s:
                i=b.index(s[0]); tested.append(any(t.get("tool") in ("run_query","execute_sql") for t in b[:i]))
        agg["P1"].append(len(p1)); agg["P2"].append(sum(1 for x in R if x.get("phase2_passed")))
        agg["conv"].append(100*agg["P2"][-1]/len(p1))
        agg["coins in"].append(st.mean(bin_)); agg["<3 in"].append(sum(1 for v in bin_ if v<3)); agg["<6 in"].append(sum(1 for v in bin_ if v<6))
        agg["p1 coins"].append(st.mean(p1cost)); agg["p1 wrong subs"].append(st.mean(wrong1)); agg["p1 1st-try"].append(100*sum(1 for v in wrong1 if v==0)/len(p1))
        agg["p1 asks"].append(st.mean(asks1)); agg["p2 asks"].append(st.mean(asks2)); agg["p2 queries"].append(st.mean(q2))
        agg["p2 1st-sub right%"].append(100*sum(first2)/max(1,len(first2))); agg["p2 tested 1st%"].append(100*sum(tested)/max(1,len(tested)))
        for k in ["pass","wrong, budget exhausted","wrong, stopped w/ coins","no submit: <3 coins entering","no submit: spent out exploring","no submit: stopped w/ coins"]:
            agg["  "+k].append(cls[k])
    out[arm]=agg
keys=list(next(iter(out.values())).keys())
print(f"{'(mean of 3 runs; per P1-pass task)':38}"+"".join(f"{a:>13}" for a in out))
for k in keys:
    print(f"{k:38}"+"".join(f"{st.mean(out[a][k]):13.2f}" for a in out))
