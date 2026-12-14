#!/usr/bin/env python3
"""The no-ontology baseline (scenario 0, 2026-12-14) per database, against scenarios 1 and 2 of the same platform.

    Databricks  S0 dbx_genie_space_raw          Genie space on raw data, no Genie Ontology
                S1 dbx_genie_ontology_no_mv     Genie One (ontology) on raw data
                S2 dbx_genie_ontology_genie_mv  Genie One + Genie-generated Metric Views
    Snowflake   S0 sf_cortex_no_ontology        Cortex Agent on raw data, no Cortex Sense context
                S1 sf_cortex_sense_raw          Cortex Sense on raw data
                S2 sf_cortex_sense_coco_views   Cortex Sense + Cortex Code-generated Semantic Views

For the scenario 0 repetition in progress (read from its log), every database whose Query tasks all have a
verdict is compared, on exactly those tasks, with scenario 1 and 2's best run (highest mean reward over all
410 tasks) and their 3-run mean. Finished scenario 0 repetitions are shown as rows too. A consolidated table
over all finished databases follows.

    .venv-adk/bin/python scripts/baseline_by_db.py --platform dbx|sf|auto [--db NAME] [--wait-new-db STATEFILE]

--wait-new-db blocks until a database completes that STATEFILE has not seen, prints the report for it (and
the consolidated table), records it and exits; 'auto' follows whichever platform's run is in progress.
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WS = ROOT.parent.parent
PLATFORMS = {
    "dbx": ("Databricks", [
        ("S0", "dbx_genie_space_raw", ROOT, "Genie space, no ontology"),
        ("S1", "dbx_genie_ontology_no_mv", WS / "BIRD-Interact-genie-space/BIRD-Interact-ADK", "Genie One, raw data"),
        ("S2", "dbx_genie_ontology_genie_mv", WS / "BIRD-Interact-genie-mv/BIRD-Interact-ADK", "Genie One + Genie MVs"),
    ]),
    "sf": ("Snowflake", [
        ("S0", "sf_cortex_no_ontology", ROOT, "Cortex, no Sense context"),
        ("S1", "sf_cortex_sense_raw", ROOT, "Cortex Sense, raw data"),
        ("S2", "sf_cortex_sense_coco_views", ROOT, "Cortex Sense + CoCo views"),
    ]),
}
VERDICT = re.compile(r"<== (\S+): (PASS both phases|PASS phase 1|fail|error)\s+reward=([0-9.]+)")
REP = re.compile(r"=== repetition (\d+) of (\d+) ===")


def db_map(path) -> dict:
    """task -> database, from a run file's own `database` field (task ids such as insider_trading_M_1 make
    the id itself unreliable)."""
    return {r["task_id"]: r.get("database") or r["task_id"].rsplit("_", 1)[0] for r in json.load(open(path))["results"]}


def load_run(path) -> dict:
    d = json.load(open(path))
    return {r["task_id"]: (str(r.get("phase1_passed")).lower() == "true", str(r.get("phase2_passed")).lower() == "true",
                           float(r.get("total_reward") or 0)) for r in d["results"]}


def runs_of(backend, root):
    return [load_run(p) for p in sorted(glob.glob(str(root / f"results/{backend}_vs_0910/{backend}_run0[123]_*.json")))]


def live(backend):
    """(label, {task: (p1, p2, reward)}, errors) for the repetition in progress."""
    log = ROOT / f"logs/{backend}_vs_0910/{backend}.log"
    if not log.exists():
        return None, {}, 0
    text = log.read_text(errors="replace")
    reps = list(REP.finditer(text))
    label = f"rep {reps[-1].group(1)} of {reps[-1].group(2)}" if reps else "rep 1"
    if reps:
        text = text[reps[-1].end():]
    out, errors = {}, 0
    for m in VERDICT.finditer(text):
        out[m.group(1)] = (m.group(2).startswith("PASS"), m.group(2) == "PASS both phases", float(m.group(3)))
        errors += m.group(2) == "error"
    return label, out, errors


def stats(run, tasks):
    v = [run[t] for t in tasks if t in run]
    n = len(v)
    if not n:
        return None
    return n, sum(x[0] for x in v) / n, sum(x[1] for x in v) / n, sum(x[2] for x in v) / n


def mean_stats(runs, tasks):
    ss = [s for s in (stats(r, tasks) for r in runs) if s]
    if not ss:
        return None
    return ss[0][0], *(sum(s[i] for s in ss) / len(ss) for i in (1, 2, 3))


def best_run(runs, all_tasks):
    return max(runs, key=lambda r: sum(r[t][2] for t in all_tasks if t in r)) if runs else None


def table(title, rows):
    out = [f"\n{title}", "| | Tasks | P1 | P2 | Reward |", "|---|---:|---:|---:|---:|"]
    for name, s in rows:
        if s:
            out.append(f"| {name} | {s[0]} | {100 * s[1]:.1f}% | {100 * s[2]:.1f}% | {s[3]:.3f} |")
    return "\n".join(out)


def report(platform, only_dbs=None):
    pname, scen = PLATFORMS[platform]
    (_, b0, _, l0), (_, b1, r1root, l1), (_, b2, r2root, l2) = scen
    s1, s2 = runs_of(b1, r1root), runs_of(b2, r2root)
    dbs = db_map(sorted(glob.glob(str(r1root / f"results/{b1}_vs_0910/{b1}_run01_*.json")))[0])
    all_tasks = set(dbs)
    per_db = defaultdict(set)
    for t, d in dbs.items():
        per_db[d].add(t)
    label, cur, errors = live(b0)
    done_s0 = runs_of(b0, ROOT)
    finished = sorted(d for d, ts in per_db.items() if ts <= set(cur))
    best1, best2 = best_run(s1, all_tasks), best_run(s2, all_tasks)
    lines = []

    def rows_for(tasks):
        rows = [(f"**S0 {l0}** ({label})", stats(cur, tasks))]
        rows += [(f"S0 rep {i + 1} (done)", stats(r, tasks)) for i, r in enumerate(done_s0) if i + 1 < int((label or "rep 1").split()[1])]
        rows += [(f"S1 {l1}, best run", stats(best1, tasks)), (f"S1 3-run mean", mean_stats(s1, tasks)),
                 (f"S2 {l2}, best run", stats(best2, tasks)), (f"S2 3-run mean", mean_stats(s2, tasks))]
        return rows

    for d in (only_dbs or finished):
        if d in finished:
            lines.append(table(f"### {pname} · {d} ({len(per_db[d])} tasks)", rows_for(per_db[d])))
    done_tasks = set().union(*(per_db[d] for d in finished)) if finished else set()
    if done_tasks:
        lines.append(table(f"### {pname} · consolidated over {len(finished)} finished databases", rows_for(done_tasks)))
    lines.append(f"\n{pname} S0 {label}: {len(cur)} of {len(all_tasks)} tasks graded, {len(finished)} of {len(per_db)} databases "
                 f"complete, {errors} 'error' verdicts.")
    return "\n".join(lines), finished, label


def active_platform():
    best, when = "dbx", 0.0
    for p, (_, scen) in PLATFORMS.items():
        log = ROOT / f"logs/{scen[0][1]}_vs_0910/{scen[0][1]}.log"
        if log.exists() and log.stat().st_mtime > when:
            best, when = p, log.stat().st_mtime
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", choices=["dbx", "sf", "auto"], default="auto")
    ap.add_argument("--db", action="append")
    ap.add_argument("--wait-new-db", metavar="STATEFILE")
    a = ap.parse_args()
    if not a.wait_new_db:
        p = active_platform() if a.platform == "auto" else a.platform
        print(report(p, a.db)[0])
        return
    sf = Path(a.wait_new_db)
    seen = set(json.loads(sf.read_text())) if sf.exists() else set()
    while True:
        p = active_platform() if a.platform == "auto" else a.platform
        text, finished, label = report(p)
        new = [d for d in finished if f"{p}:{label}:{d}" not in seen]
        if new:
            print(report(p, new)[0])
            seen |= {f"{p}:{label}:{d}" for d in finished}
            sf.write_text(json.dumps(sorted(seen)))
            return
        time.sleep(60)


if __name__ == "__main__":
    main()
