#!/usr/bin/env python3
"""Is the parity record (warehouse W8 step 5) complete and consistent? The required lines come from the model files:
for each metric and calc a `total`, and one line for each relationship its rows reach (each role, and each embedded
relationship behind it) and each level W8 compares (the leaf, and the lowest level above it).

  parity_gate.py --list <repo>   the required lines: each group of objects, then its checks. Run it before the first query.
  parity_gate.py <repo>          check context/parity.tsv against them. Exit 1 on a gap.

Also fails: a `fail` line; a `match` that does not agree with its own numbers (totals within 0.5 %, a grouping with
groups above 0 and none outside the tolerance); a gap reason W8 does not list; a metric file that defines no object.
The numbers are the builder's: this script does not query.
"""
import csv
import pathlib
import re
import sys
from collections import defaultdict

import yaml

GAPS = r"gap: (?:no rows|zero on both sides|(?:orphan rows|NULL keys|NULL names) [1-9][\d,]*)"
listing = "--list" in sys.argv
root = pathlib.Path([a for a in sys.argv[1:] if a != "--list"][0])


def num(x):
    try:
        return float((x or "").replace(",", ""))
    except ValueError:
        return None


docs, bad = [], []
for p in sorted(root.rglob("*.yml")):
    rel = p.relative_to(root)
    if rel.parts[0] in ("brief", "context", "design") or rel.parts[0].startswith("."):
        continue
    d = yaml.safe_load(p.read_text())
    if isinstance(d, dict) and d.get("object_type"):
        docs.append(d)
    elif rel.parts[0] in ("metrics", "calculations"):
        bad.append(f"defines no object, delete it with drop_sml.py: {rel}")
of = lambda t: {d["unique_name"]: d for d in docs if d["object_type"] == t}  # noqa: E731
metrics, calcs, dims, models = of("metric"), of("metric_calc"), of("dimension"), of("model")
if not metrics or not models:
    sys.exit("PARITY FAIL - no metric or no model found")


def levels(dim, leaf):
    """The visible level a relationship lands on, and the lowest level above it in each hierarchy."""
    hidden = {a["unique_name"] for a in dim.get("level_attributes") or [] if a.get("is_hidden")}
    out = []
    for h in dim.get("hierarchies") or []:
        names = [x["unique_name"] for x in h["levels"]]
        if leaf in names:
            i = names.index(leaf)
            hide = hidden | {x["unique_name"] for x in h["levels"] if x.get("is_hidden")}
            out += [n for n in [leaf] + names[max(i - 1, 0):i] if n not in hide and n not in out]
    return out


def above(dim, level, landing):
    """An embedded relationship is reached only from the landing level or a level above it."""
    if level in (None, landing):
        return True
    rows = [[x["unique_name"] for x in h["levels"]] for h in dim.get("hierarchies") or []]
    return any(level in r and landing in r and r.index(level) < r.index(landing) for r in rows)


def reach(rel, path=(), seen=(), where=()):
    """Checks of one relationship: {(role, dimension path, level): `<relationship> > <embedded relationship>: <level>`}."""
    to = rel["to"]
    dim = dims.get(to.get("dimension"))
    if dim is None or to["dimension"] in seen:
        return {}
    path, where = (*path, rel["unique_name"]), (*where, rel.get("role_play") or "", to["dimension"])
    out = {(*where, n): f"{' > '.join(path)}: {n}" for n in levels(dim, to["level"])}
    for r in dim.get("relationships") or []:
        if r["to"].get("dimension") and above(dim, r["from"].get("level"), to["level"]):
            out |= reach(r, path, (*seen, to["dimension"]), where)
    return out


by_dataset = defaultdict(dict)
for m in models.values():
    for r in m.get("relationships") or []:
        by_dataset[r["from"]["dataset"]] |= reach(r)


def required(name, seen=()):
    if name in metrics:
        return by_dataset[metrics[name]["dataset"]]
    if name not in calcs or name in seen:
        return None
    parts = [required(n, (*seen, name)) for n in dict.fromkeys(re.findall(r"\[([^\]]+)\]", calcs[name]["expression"]))]
    parts = [p for p in parts if p is not None]
    return {k: c for k, c in parts[0].items() if all(k in p for p in parts)} if parts else None


need = {}
for n in [*metrics, *calcs]:
    r = required(n)
    if r is None:
        bad.append(f"no metric found in the expression of the calc: {n}")
    need[n] = ["total", *dict.fromkeys((r or {}).values())]
if listing:
    groups = defaultdict(list)
    for n, cs in need.items():
        groups[tuple(cs)].append(n)
    for cs, ns in groups.items():
        print(f"## {len(ns)} object(s): {'; '.join(ns)}", *cs, "", sep="\n")
    print(f"# {len(need)} metrics and calcs, {sum(map(len, need.values()))} lines")
    sys.exit()

tsv = root / "context/parity.tsv"
if not tsv.is_file():
    sys.exit("PARITY FAIL - no context/parity.tsv")
rows = list(csv.DictReader(tsv.open(), delimiter="\t"))
if not rows or not {"object", "check", "groups", "differ", "model", "warehouse", "result"} <= set(rows[0]):
    sys.exit("PARITY FAIL - context/parity.tsv is empty or lacks a column of W8 step 5")
done, totals = set(), {r["object"]: (num(r["model"]), num(r["warehouse"])) for r in rows if r["check"] == "total"}
for r in rows:
    what, res = f"{r['object']} by {r['check']}", r["result"] or ""
    done.add((r["object"], r["check"]))
    if res == "match":
        if r["check"] == "total":
            a, b = totals[r["object"]]
            odd = a is None or b is None or abs(a - b) > 0.005 * abs(b)
        else:
            odd = not num(r["groups"]) or num(r["differ"]) != 0
        if odd:
            bad.append(f"match does not follow from its numbers: {what}")
    elif not re.fullmatch(GAPS, res) or (res == "gap: no rows" and (r["check"] == "total" or num(r["groups"]))):
        bad.append(f"{res or 'no result'}: {what}")
    elif res.startswith("gap: zero on both sides") and any(totals.get(r["object"], (1, 1))):
        bad.append(f"not zero in total: {what}")
missing = defaultdict(list)
for n, cs in need.items():
    for c in cs:
        if (n, c) not in done:
            missing[c].append(n)
for c, ns in missing.items():
    bad.append(f"not compared: {c}: {len(ns)} metric(s): {'; '.join(ns[:3])}{' ...' if len(ns) > 3 else ''}")
print(*bad[:60], sep="\n") if bad else None
print(f"PARITY {'FAIL' if bad else 'PASS'} - {len(need)} metrics and calcs, {sum(map(len, need.values()))} required lines, "
      f"{len(rows)} recorded, {len(bad)} problem(s)")
sys.exit(bool(bad))
