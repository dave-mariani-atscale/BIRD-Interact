#!/usr/bin/env python3
"""Check that a no-log AO bundle holds nothing from a query log (warehouse W1 item 2). Exit 1 if it does.

The join and attribute lists are empty, or hold only AO's own drafts for link tables: every attribute has
`source: bridgeTable`, and every join is between two tables one draft names. Usage: bundle_check.py <bundle dir>
"""
import re
import sys
from pathlib import Path

import yaml

d = Path(sys.argv[1])
joins = yaml.safe_load((d / "log-joins.yaml").read_text())["joins"] or []
attrs = yaml.safe_load((d / "sql-attributes.yaml").read_text())["sql_attributes"] or []
bad = [f"attribute {a['name']}: source {a['source']}" for a in attrs if a["source"] != "bridgeTable"]
drafts = [set(re.findall(r"[\w.]+", a["expression"])) for a in attrs if a["source"] == "bridgeTable"]
for j in joins:
    ends = {j[k].rsplit(".", 1)[0] for k in ("source", "target")}
    if not any(ends <= t for t in drafts):
        bad.append(f"join {j['source']} = {j['target']}: in no link-table draft")
print("\n".join(f"FAIL: {b}" for b in bad) or f"BUNDLE PASS - {len(attrs)} link-table draft(s), {len(joins)} join(s) from them")
sys.exit(bool(bad))
