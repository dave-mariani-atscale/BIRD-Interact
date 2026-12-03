"""Phase-1 comparison, Opus 5.5 vs Sonnet 5, AtScale (modified harness) and raw arms. Mean of 3 runs unless stated."""
import json, glob, os, collections, statistics as st
CEN=json.load(open(os.path.expanduser("~/workspace/atscale/bird-atscale-models-no-gold-930/census/census_rev5_final.json")))
UNS={t for t,v in CEN.items() if v.get("tier") in ("T1","T2")}
ARMS={
 "Opus ATS":[f"results/mh_opus55_sonnet5_20261113_rep{r}_merged.json" for r in (1,2,3)],
 "Sonnet ATS":[f"results/mh_sonnet5_rule_rep{r}_merged.json" for r in (1,2,3)],
 "Opus raw":[f"results/mh_opus55_raw_20261113_rep{r}_merged.json" for r in (1,2,3)],
 "Sonnet raw":["results/full0908_raw_run01_repaired.json",glob.glob("results/full0908_raw_run02_2*.json")[0],glob.glob("results/full0908_raw_run03_2*.json")[0]]}
P1OK=lambda t:"Phase 1 correct" in str(t.get("result",""))
QT=("run_query","execute_sql")
def p1part(x):
    tr=x.get("tool_trajectory") or []
    for i,t in enumerate(tr):
        if t.get("tool")=="submit_sql" and P1OK(t): return tr[:i+1]
    return tr
def fail_kind(x):
    tr=x.get("tool_trajectory") or []; subs=[t for t in tr if t.get("tool")=="submit_sql"]; end=x.get("budget_remaining")
    if not tr: return "crash/no trajectory"
    if not subs: return "never submitted: budget gone" if end is not None and end<3 else "never submitted: stopped w/ coins"
    return "wrong, budget exhausted" if end is not None and end<3 else "wrong, stopped w/ coins"
out={}; sets={}
for arm,files in ARMS.items():
    A=collections.defaultdict(list); sets[arm]=[]
    for f in files:
        R=json.load(open(f))["results"]; assert len(R)==410
        P={x["task_id"] for x in R if x.get("phase1_passed")}; sets[arm].append(P)
        A["P1 (of 410)"].append(len(P)); A["P1 achievable (of 317)"].append(len(P-UNS)); A["P1 on T1/T2 'unsolvable'"].append(len(P&UNS))
        subs1=[]; coins=[]; asks=[]; qs=[]; nsub=[]; firstok=[]; tested=[]
        fk=collections.Counter()
        for x in R:
            a=p1part(x); s=[t for t in a if t.get("tool")=="submit_sql"]
            asks.append(sum(t.get("tool")=="ask_user" for t in a)); qs.append(sum(t.get("tool") in QT for t in a)); nsub.append(len(s))
            if s:
                firstok.append(P1OK(s[0])); i=a.index(s[0]); tested.append(any(t.get("tool") in QT for t in a[:i]))
            if x.get("phase1_passed"): coins.append(sum(t.get("cost",0) for t in a))
            elif x["task_id"] not in UNS: fk[fail_kind(x)]+=1
        A["1st submit right % (tasks w/ submit)"].append(100*st.mean(firstok)); A["queried before 1st submit %"].append(100*st.mean(tested))
        A["asks / task"].append(st.mean(asks)); A["queries / task"].append(st.mean(qs)); A["P1 submits / task"].append(st.mean(nsub))
        A["coins to pass P1 (passes)"].append(st.mean(coins))
        for k in ["wrong, budget exhausted","wrong, stopped w/ coins","never submitted: budget gone","never submitted: stopped w/ coins","crash/no trajectory"]:
            A["  achievable fail: "+k].append(fk[k])
    out[arm]=A
print(f"{'':42}"+"".join(f"{a:>12}" for a in out))
for k in out["Opus ATS"]: print(f"{k:42}"+"".join(f"{st.mean(out[a][k]):12.2f}" for a in out))
print("\nPaired P1 (same run index): Opus-only / Sonnet-only / both / neither   [Opus-only on T1/T2]")
for pair in (("Opus ATS","Sonnet ATS"),("Opus raw","Sonnet raw")):
    for r in range(3):
        o,s=sets[pair[0]][r],sets[pair[1]][r]
        print(f"  {pair[0][5:]:4} run {r+1}: {len(o-s):4} {len(s-o):4} {len(o&s):4} {410-len(o|s):4}   [{len((o-s)&UNS)} / {len((s-o)&UNS)}]")
# ever-pass across 3 runs
for a in out: print(f"ever passed P1 in any of 3 runs, {a}: {len(set().union(*sets[a]))}  all 3 runs: {len(set.intersection(*sets[a]))}")
