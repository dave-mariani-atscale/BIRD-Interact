#!/usr/bin/env python3
"""Leakage checks of bird B8 step 7 that need no judgement. Exit 1 on any hit.

  masked phrase  an is_mask term of two or more words in the brief that is not in the KB text (B2)
  question text  six consecutive words of a question that are not in the KB text
  task id        an instance_id
  withheld entry an object that cites a withheld KB entry (B5) as its source, or is named after it
  cutoff         a number from a withheld definition, that no other KB entry states, beside a comparison

Case, punctuation and hyphens are ignored. Reads every .yml, .yaml and .md file of the repo but brief/, context/ and design/.
Usage: leak_gate.py --model-dir DIR --kb KB.jsonl --withheld IDS.txt [--brief BRIEF.json]
"""
import argparse
import json
import pathlib
import re
import sys

import yaml

SKIP = {"brief", "context", "design", ".git", ".claude"}


def norm(s):
    return " " + " ".join(re.findall(r"[a-z0-9]+", s.lower())) + " "


def walk(o):
    if isinstance(o, dict):
        yield o
        o = list(o.values())
    for v in o if isinstance(o, list) else []:
        yield from walk(v)


def published(p):
    """Each YAML value and comment on its own, so neighbouring fields never join into a phrase; a .md file by paragraph."""
    text = p.read_text()
    if p.suffix == ".md":
        return text.split("\n\n")
    out = re.findall(r"(?:^|\s)#\s(.*)", text)
    for n in walk(yaml.safe_load(text)):
        for k, v in n.items():
            out += [str(k)] + [str(x) for x in (v if isinstance(v, list) else [v]) if not isinstance(x, (dict, list))]
    return out


ap = argparse.ArgumentParser()
ap.add_argument("--model-dir", required=True)
ap.add_argument("--kb", required=True)
ap.add_argument("--withheld", required=True, help="output of bird-brief.md --withheld-ids")
ap.add_argument("--brief")
a = ap.parse_args()
root = pathlib.Path(a.model_dir)
nodes = list(walk(json.loads(pathlib.Path(a.brief or root / "brief/task_brief.json").read_text())))
entries = [json.loads(ln) for ln in open(a.kb) if ln.strip()]
kb = " | ".join(norm(str(e.get(k, ""))) for e in entries
                for k in ("knowledge", "description", "definition"))
masked = {norm(n["term"]) for n in nodes if n.get("is_mask") and n.get("term")}
masked = {t for t in masked if len(t.split()) > 1 and t not in kb}
grams = set()
for n in nodes:
    for k in ("amb_user_query", "query"):
        if isinstance(n.get(k), str):
            w = norm(n[k]).split()
            grams |= {" " + " ".join(w[i:i + 6]) + " " for i in range(len(w) - 5)}
grams = {g for g in grams if g not in kb}
ids = {norm(n["instance_id"]) for n in nodes if n.get("instance_id")}
if not ids or not grams:
    sys.exit("LEAK GATE CANNOT RUN - no task or question found in the brief")
withheld = {int(x) for x in open(a.withheld).read().split()}
hidden = [e for e in entries if e["id"] in withheld]
if len(hidden) != len(withheld):
    sys.exit("LEAK GATE CANNOT RUN - a withheld id is not in the KB")
NUM = r"(?<![\w.])\d+(?:\.\d+)?(?![\w]|\.\d)"
open_text = " ".join(str(e.get(k, "")) for e in entries if e["id"] not in withheld for k in ("knowledge", "description", "definition"))
cutoffs = {n for e in hidden for n in re.findall(NUM, str(e["definition"]))} - set(re.findall(NUM, open_text)) - {"0", "1", "100"}
COMPARE = r"(?:[<>]=?|exceeds?|(?:greater|less|more|fewer|higher|lower|longer|shorter|older|younger) than|at least|at most|above|below|over|under|within|between|top)"
CUT = {n: re.compile(rf"{COMPARE}\s*[^.;)\d]{{0,24}}?(?<![\w.]){re.escape(n)}(?![\w]|\.\d)"
                     rf"|(?<![\w.]){re.escape(n)}\W+(?:\w+\W+)?or (?:more|less|fewer|older|above|below|higher|lower)", re.I) for n in cutoffs}
names = {norm(e["knowledge"]): e["id"] for e in hidden}
others = [norm(e["knowledge"]) for e in entries if e["id"] not in withheld]
files = [p for p in sorted(root.rglob("*")) if p.suffix in (".yml", ".yaml", ".md") and not SKIP & set(p.relative_to(root).parts)]
hits = []
for p in files:
    raw = published(p)
    text = " | ".join(norm(v) for v in raw)
    rel = p.relative_to(root)
    if p.suffix != ".md":
        for n in walk(yaml.safe_load(p.read_text())):
            m = re.fullmatch(r"bird:kb\.(\d+)", str(n.get("source", "")))
            if m and int(m[1]) in withheld:
                hits.append(("withheld entry", f"source {m[0]}", rel))
            for k in ("unique_name", "label"):  # "<Name> (<which terms>)" may name one in the brackets (B6)
                label = norm(re.sub(r"\(.*?\)", " ", str(n.get(k, ""))))
                hits += [("withheld entry", f"{k} {n[k]}", rel) for w in names if w in label and not any(w in o and o in label for o in others)]
    hits += [("cutoff", c, rel) for c, r in CUT.items() if any(r.search(v) for v in raw)]
    for kind, terms in (("masked phrase", masked), ("question text", grams), ("task id", ids)):
        hits += [(kind, t.strip(), p.relative_to(root)) for t in sorted(terms) if t in text]
print(f"{len(files)} files x {len(masked)} masked phrases, {len(grams)} question six-word runs, {len(ids)} task ids, {len(hidden)} withheld entries, {len(cutoffs)} cutoffs")
for h in hits:
    print("  [%s] '%s' in %s" % h)
print(f"LEAK {'FAIL' if hits else 'PASS'} - {len(hits)} hit(s)")
sys.exit(bool(hits))
