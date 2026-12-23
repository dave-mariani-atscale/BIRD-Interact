#!/usr/bin/env python3
"""Is the parity record (warehouse W8 step 5) complete and consistent? Every metric and calc needs a `total` line and a grouping line in
context/parity.tsv, and no line may be `fail`. A `match` must agree with its own
numbers: totals within 0.5 %, a grouping with groups above 0 and none outside the tolerance. The numbers are the builder's: it does not query. Usage: parity_gate.py <repo>. Exit 1 on a gap.
"""
import csv
import pathlib
import sys

import yaml

root = pathlib.Path(sys.argv[1])
tsv = root / "context/parity.tsv"
if not tsv.is_file():
    sys.exit("PARITY FAIL - no context/parity.tsv")
rows = list(csv.DictReader(tsv.open(), delimiter="\t"))
if not rows or not {"object", "check", "groups", "differ", "model", "warehouse", "result"} <= set(rows[0]):
    sys.exit("PARITY FAIL - context/parity.tsv is empty or lacks a column of W8 step 5")
def num(x):
    try:
        return float((x or "").replace(",", ""))
    except ValueError:
        return None
def odd(r):
    if r["check"] == "total":
        a, b = num(r["model"]), num(r["warehouse"])
        return a is None or b is None or abs(a - b) > 0.005 * abs(b)
    return not num(r["groups"]) or num(r["differ"]) != 0
names = [yaml.safe_load(p.read_text())["unique_name"] for d in ("metrics", "calculations") for p in sorted((root / d).rglob("*.yml"))]
if not names:
    sys.exit("PARITY FAIL - no metric or calc found")
total = {r["object"] for r in rows if r["check"] == "total"}
grouped = {r["object"] for r in rows if r["check"] != "total"}
bad = [f"no total: {n}" for n in names if n not in total] + [f"no grouping: {n}" for n in names if n not in grouped]
bad += [f"{r['result']}: {r['object']} by {r['check']}" for r in rows if r["result"] != "match" and not (r["result"] or "").startswith("gap: ")]
bad += [f"match does not follow from its numbers: {r['object']} by {r['check']}" for r in rows if r["result"] == "match" and odd(r)]
print(*bad, sep="\n") if bad else None
print(f"PARITY {'FAIL' if bad else 'PASS'} - {len(names)} metrics and calcs, {len(rows)} comparisons, {len(bad)} problem(s)")
sys.exit(bool(bad))
