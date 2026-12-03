"""Which census-'unsolvable' tasks (T1/T2 for P1; plus gold_p2/content_p2/order_p2 for P2) did each arm pass, and how consistently?"""
import json, glob, os, collections, re
CEN=json.load(open(os.path.expanduser("~/workspace/atscale/bird-atscale-models-no-gold-930/census/census_rev5_final.json")))
ARMS={
 "OpusATS":[f"results/mh_opus55_sonnet5_20261113_rep{r}_merged.json" for r in (1,2,3)],
 "SonATS":[f"results/mh_sonnet5_rule_rep{r}_merged.json" for r in (1,2,3)],
 "OpusRaw":[f"results/mh_opus55_raw_20261113_rep{r}_merged.json" for r in (1,2,3)],
 "SonRaw":["results/full0908_raw_run01_repaired.json",glob.glob("results/full0908_raw_run02_2*.json")[0],glob.glob("results/full0908_raw_run03_2*.json")[0]]}
p1=collections.defaultdict(dict); p2=collections.defaultdict(dict)
for a,fs in ARMS.items():
    for f in fs:
        for x in json.load(open(f))["results"]:
            p1[a][x["task_id"]]=p1[a].get(x["task_id"],0)+bool(x.get("phase1_passed")); p2[a][x["task_id"]]=p2[a].get(x["task_id"],0)+bool(x.get("phase2_passed"))
def kind(v):
    w=v.get("why") or ""
    m=re.match(r"(G-[A-Z]+)",w)
    if m: return m.group(1)
    if "order=true" in w: return "ORDER-undetermined"
    return (w[:25] or "none")
uns1=[t for t,v in CEN.items() if v["tier"] in ("T1","T2")]
print(f"P1-unsolvable tasks: {len(uns1)}")
print("census fields sample:", {k:CEN[uns1[0]][k] for k in ("tier","ever_p1_strict","ever_p1","p1_raw","p1_as","n_raw","n_as","verdict","sub","gap","conf")})
print("\nBy tier/kind: n | tasks passed P1 in 3/3, 2/3, 1/3 runs (OpusATS) | SonATS 3/2/1 | OpusRaw 3/2/1 | SonRaw 3/2/1")
g=collections.defaultdict(list)
for t in uns1: g[(CEN[t]["tier"],kind(CEN[t]))].append(t)
def dist(a,ts): c=collections.Counter(p1[a].get(t,0) for t in ts); return f"{c[3]:2}/{c[2]:2}/{c[1]:2}"
for k,ts in sorted(g.items(),key=lambda kv:-len(kv[1])):
    print(f"  {k[0]} {k[1]:22} {len(ts):3} | "+" | ".join(dist(a,ts) for a in ARMS))
print(f"  {'ALL':25} {len(uns1):3} | "+" | ".join(dist(a,uns1) for a in ARMS))
print("\nT1/T2 tasks Opus+AtScale passed P1 at least twice (candidates to reclassify):")
for t in sorted(uns1,key=lambda t:(-p1["OpusATS"].get(t,0),t)):
    n=p1["OpusATS"].get(t,0)
    if n>=2: print(f"  {t:40} {CEN[t]['tier']} OpusATS {n}/3 SonATS {p1['SonATS'].get(t,0)}/3 OpusRaw {p1['OpusRaw'].get(t,0)}/3 SonRaw {p1['SonRaw'].get(t,0)}/3 | census p1_as {CEN[t].get('p1_as')}/{CEN[t].get('n_as')} | {(CEN[t].get('why') or '')[:90]}")
print("\nP2-only unsolvable flags (task not T1/T2): passes of P2")
for flag in ("gold_p2","content_p2","order_p2","float32_p2"):
    ts=[t for t,v in CEN.items() if v["tier"] not in ("T1","T2") and v.get(flag)]
    c={a:collections.Counter(p2[a].get(t,0) for t in ts) for a in ARMS}
    print(f"  {flag:11} n={len(ts):3} | "+" | ".join(f"{a} {c[a][3]}/{c[a][2]}/{c[a][1]}" for a in ARMS))
print("\nAchievable (non-T1/T2) tasks NEVER passed P1 by Opus+AtScale in 3 runs:")
nv=[t for t,v in CEN.items() if v["tier"] not in ("T1","T2") and p1["OpusATS"].get(t,0)==0]
print(f"  {len(nv)}:", ", ".join(f"{t}(Son {p1['SonATS'].get(t,0)}/3)" for t in sorted(nv)))
