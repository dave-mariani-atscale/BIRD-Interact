"""What the adjusted rates become if census rev5 retires tasks these 12 runs passed (rule from the census docs: a live pass retires a task)."""
import json, glob, os, collections
CEN=json.load(open(os.path.expanduser("~/workspace/atscale/bird-atscale-models-no-gold-930/census/census_rev5_final.json")))
ARMS={"OpusATS":[f"results/mh_opus55_sonnet5_20261113_rep{r}_merged.json" for r in (1,2,3)],"SonATS":[f"results/mh_sonnet5_rule_rep{r}_merged.json" for r in (1,2,3)],
 "OpusRaw":[f"results/mh_opus55_raw_20261113_rep{r}_merged.json" for r in (1,2,3)],"SonRaw":["results/full0908_raw_run01_repaired.json",glob.glob("results/full0908_raw_run02_2*.json")[0],glob.glob("results/full0908_raw_run03_2*.json")[0]]}
runs={a:[{x["task_id"]:(bool(x.get("phase1_passed")),bool(x.get("phase2_passed"))) for x in json.load(open(f))["results"]} for f in fs] for a,fs in ARMS.items()}
cnt=lambda a,t,ph:sum(r.get(t,(0,0))[ph] for r in runs[a])
U1={t for t,v in CEN.items() if v["tier"] in ("T1","T2")}
U2=U1|{t for t,v in CEN.items() if v.get("gold_p2") or v.get("content_p2") or v.get("order_p2")}
def retire(U,ph,k,arms): return {t for t in U if any(cnt(a,t,ph)>=k for a in arms)}
print(f"rev5: P1-unsolvable {len(U1)}, P2-unsolvable {len(U2)}")
for label,k,arms in (("passed >=1 run, any of the 4 arms",1,list(ARMS)),("passed >=2 of 3 runs in some arm",2,list(ARMS)),("passed 3 of 3 in some arm",3,list(ARMS)),("passed >=2 of 3, AtScale arms only",2,["OpusATS","SonATS"])):
    r1=retire(U1,0,k,arms); r2=retire(U2,1,k,arms)
    n1=410-len(U1)+len(r1); n2=410-len(U2)+len(r2)
    print(f"\n{label}: retire {len(r1)} at P1 -> achievable {n1}; retire {len(r2)} at P2 -> achievable {n2}")
    t1=collections.Counter(CEN[t]["tier"] for t in r1); print("   P1 retired by tier:",dict(t1))
    for a in ("OpusATS","SonATS","OpusRaw"):
        old=[100*sum(1 for t,v in r.items() if v[0] and t not in U1)/(410-len(U1)) for r in runs[a]]
        new=[100*sum(1 for t,v in r.items() if v[0] and t not in (U1-r1))/n1 for r in runs[a]]
        o2=[100*sum(1 for t,v in r.items() if v[1] and t not in U2)/(410-len(U2)) for r in runs[a]]
        w2=[100*sum(1 for t,v in r.items() if v[1] and t not in (U2-r2))/n2 for r in runs[a]]
        f=lambda L:"/".join(f"{x:.1f}" for x in L)
        print(f"   {a:8} adj P1 {f(old)} -> {f(new)} | adj P2 {f(o2)} -> {f(w2)}")
print("\nAchievable-at-P1 tasks no arm passed in any of the 12 runs:")
print("  ",sorted(t for t in CEN if t not in U1 and all(cnt(a,t,0)==0 for a in ARMS)))
print("Achievable at P1, never passed by either AtScale arm (6 runs):")
print("  ",sorted(t for t in CEN if t not in U1 and all(cnt(a,t,0)==0 for a in ("OpusATS","SonATS"))))
print("\nT1 tasks passed by anyone, with counts (OpusATS/SonATS/OpusRaw/SonRaw):")
for t in sorted(U1):
    if CEN[t]["tier"]=="T1" and any(cnt(a,t,0) for a in ARMS): print(f"   {t:40} {'/'.join(str(cnt(a,t,0)) for a in ARMS)}  {(CEN[t].get('why') or '')[:100]}")
