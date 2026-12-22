#!/usr/bin/env python3
"""Is the parity record (sql-queries NL13) complete? Every metric and calc needs a `total` line and a grouping line in
context/parity.tsv, and no line may be `fail`. Checks the record, not the numbers. Usage: parity_gate.py <repo>. Exit 1 on a gap.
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
if not rows or not {"object", "check", "result"} <= set(rows[0]):
    sys.exit("PARITY FAIL - context/parity.tsv is empty or lacks the columns object, check, result")
names = [yaml.safe_load(p.read_text())["unique_name"] for d in ("metrics", "calculations") for p in sorted((root / d).rglob("*.yml"))]
if not names:
    sys.exit("PARITY FAIL - no metric or calc found")
total = {r["object"] for r in rows if r["check"] == "total"}
grouped = {r["object"] for r in rows if r["check"] != "total"}
bad = [f"no total: {n}" for n in names if n not in total] + [f"no grouping: {n}" for n in names if n not in grouped]
bad += [f"{r['result']}: {r['object']} by {r['check']}" for r in rows if r["result"] != "match" and not (r["result"] or "").startswith("gap: ")]
print(*bad, sep="\n") if bad else None
print(f"PARITY {'FAIL' if bad else 'PASS'} - {len(names)} metrics and calcs, {len(rows)} comparisons, {len(bad)} problem(s)")
sys.exit(bool(bad))
