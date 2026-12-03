"""Paired phase-2 comparison: tasks where BOTH models passed phase 1 in the same run index (removes selection bias)."""
import json, glob, collections, statistics as st
sys_files = {
 "ATS": ([f"results/mh_opus55_sonnet5_20261113_rep{r}_merged.json" for r in (1,2,3)], [f"results/mh_sonnet5_rule_rep{r}_merged.json" for r in (1,2,3)]),
 "raw": ([f"results/mh_opus55_raw_20261113_rep{r}_merged.json" for r in (1,2,3)], ["results/full0908_raw_run01_repaired.json", glob.glob("results/full0908_raw_run02_2*.json")[0], glob.glob("results/full0908_raw_run03_2*.json")[0]]),
}
def info(x):
    tr=x.get("tool_trajectory") or []
    for i,t in enumerate(tr):
        if t.get("tool")=="submit_sql" and "Phase 1 correct" in str(t.get("result","")):
            p2=tr[i+1:]; s=[t for t in p2 if t.get("tool")=="submit_sql"]
            return dict(bin=t.get("budget_after") or 0, first=("Phase 2 correct" in str(s[0].get("result",""))) if s else None, nsub=len(s), p2=bool(x.get("phase2_passed")))
    return None
for arm,(O,S) in sys_files.items():
    print(f"== {arm}: tasks with phase 1 passed by BOTH models, same run index")
    print(f"{'run':>4}{'both P1':>9}{'Opus P2':>9}{'Son P2':>8}{'Opus 1st ok':>12}{'Son 1st ok':>11}{'O-only P2':>10}{'S-only P2':>10}{'Opus <3in':>10}{'Son <3in':>9}")
    for r,(fo,fs) in enumerate(zip(O,S),1):
        o={x["task_id"]:x for x in json.load(open(fo))["results"]}; s={x["task_id"]:x for x in json.load(open(fs))["results"]}
        both=[k for k in o if k in s and o[k].get("phase1_passed") and s[k].get("phase1_passed")]
        io={k:info(o[k]) for k in both}; is_={k:info(s[k]) for k in both}
        n=len(both); op=sum(io[k]["p2"] for k in both); sp=sum(is_[k]["p2"] for k in both)
        of=sum(1 for k in both if io[k]["first"]); sf=sum(1 for k in both if is_[k]["first"])
        oo=sum(1 for k in both if io[k]["p2"] and not is_[k]["p2"]); so=sum(1 for k in both if is_[k]["p2"] and not io[k]["p2"])
        print(f"{r:>4}{n:>9}{op:>5}({100*op/n:4.1f})"[:0] or f"{r:>4}{n:>9}{100*op/n:9.1f}{100*sp/n:8.1f}{100*of/n:12.1f}{100*sf/n:11.1f}{oo:>10}{so:>10}{sum(1 for k in both if io[k]['bin']<3):>10}{sum(1 for k in both if is_[k]['bin']<3):>9}")
