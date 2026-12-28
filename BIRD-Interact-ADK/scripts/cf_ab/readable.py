#!/usr/bin/env python3
"""Prepare and check what a fenced build may read, before any money is spent. Exit 1 if a readable file is not clean.

Copies the sml-model-memory skill into the harness folder without its BIRD parts: its examples come from an earlier
Exchange Traded Funds model, and inputs-bird.md is replaced by the bird Context Flow. Copies the A10 gate without
comments and docstrings, which describe earlier models. Then scans the skill, the sheets and every harness script for a
path the audit would report (same pattern as audit_session.py), and the skill and the scripts for any BIRD database name.
Usage: readable.py <arm> <skill source> <a10 gate> <sheets dir> <harness dir> <BIRD data dir>
"""
import ast
import pathlib
import re
import shutil
import sys

arm, skill, gate, sheets, hd, data = sys.argv[1], *map(pathlib.Path, sys.argv[2:7])
SWAP = [  # ordered: the skill's ETF example -> a made-up retail one
    (r"exchange_traded_funds", "retail_example"), (r"EXCHANGE_TRADED_FUNDS", "RETAIL_EXAMPLE"),
    (r"Exchange Traded Funds", "Retail Example"), (r"BIRD ETF|BIRD, ETF", "retail"), (r"\betf/", "retail/"), (r"\bETF\b", "store"),
    (r"Count share classes or distinct funds\?", "Count visits or distinct stores?"), (r"funds listed on US exchanges", "stores open in the US"),
    (r"Distinct funds by ticker", "Distinct stores by number"), (r"Fund ticker symbol - the unique trading identifier", "Store number - the unique identifier"),
    (r"distinct tickersym", "distinct store_no"), (r"tickersym", "store_no"), (r"fund_analytics", "store_facts"), (r"Fund Analytics", "Store Facts"),
    (r"Assets under management, fund size, total net assets", "Net sales, revenue, turnover"), (r"\baum\b", "netsales"),
    (r"Family, Category(,| and) Exchange", r"District, Region\1 Country"), (r"Share of Funds With Positive AMV", "Share of Stores With Sales"),
    (r"skip_ids: \[3, 11\]", "skip_ids: [101, 102]"), (r" Census: \S+", ""), (r"github\.com/diannewood/", "github.com/example-org/"),
    (r"\bfund(s?)\b", r"store\1"), (r"\bFund(s?)\b", r"Store\1"), (r"fund_name", "store_name")]
out = hd / "sml-model-memory"
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(skill, out)
(out / "references/inputs-bird.md").unlink(missing_ok=True)
for p in out.rglob("*.md"):
    s = p.read_text()
    for a, b in SWAP:
        s = re.sub(a, b, s)
    p.write_text(s)
tree = ast.parse(gate.read_text())
for n in ast.walk(tree):
    if isinstance(n, (ast.Module, ast.FunctionDef)) and ast.get_docstring(n) is not None:
        n.body = n.body[1:] or [ast.Pass()]
(hd / gate.name).write_text(ast.unparse(tree) + "\n")

BAD = re.search(r'^BAD = re\.compile\((.*)\)$', (pathlib.Path(__file__).parent / "audit_session.py").read_text(), re.M).group(1)
BAD = re.compile(eval(BAD, {"ARM": arm}))
dbs = [d.name for d in data.iterdir() if d.is_dir() and not d.name.startswith(".")]
if not dbs:
    sys.exit(f"FAIL: no BIRD databases in {data}")
DB = re.compile("|".join(re.escape(d).replace("_", "[_ ]") for d in dbs), re.I)
FUND = re.compile(r"\bfunds?\b|\bETF\b", re.I)  # left over from the example, so SWAP needs a new line
bad = 0
harness = [(p, (BAD, DB)) for p in sorted([*hd.glob("*.py"), hd / "agents.json"])]  # the build may open any of these
for root, pats in ((out, (BAD, DB, FUND)), *harness, (sheets, (BAD,))):
    for p in [root] if root.is_file() else [q for q in root.rglob("*") if q.is_file()]:
        for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
            for m in (r.search(line) for r in pats):
                if m:
                    bad += 1
                    print(f"NOT CLEAN {p}:{i}: {line[max(0, m.start() - 40):m.end() + 60]}")
print("READABLE", "FAIL" if bad else "PASS")
sys.exit(bool(bad))
