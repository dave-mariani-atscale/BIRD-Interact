#!/usr/bin/env python3
"""Leakage checks of bird B8 step 7 that need no judgement. Exit 1 on any hit.

  masked phrase  an is_mask term of two or more words in the brief that is not in the KB text (B2)
  question text  six consecutive words of a question that are not in the KB text
  task id        an instance_id
  withheld entry an object that cites a withheld KB entry (B5) as its source, or is named after it
  cutoff         a number from a withheld definition, that no other KB entry states, beside a comparison
  input cutoff   an input of a withheld entry (the model's B6 note names them) compared with a number of that entry, in a
                 dataset `sql:`, a calc, or a sentence of a description or note. Allowed: an open entry's own cutoff, in an
                 object (or a column behind one) that cites that entry, or in a verbatim quote of it (B5)
  no B6 note     a withheld entry whose inputs no model note names: its cutoff cannot be checked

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
# Input cutoffs: the pair (input, number), because the same number is often open for something else.
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
WORDS |= {"twenty": 20, "thirty": 30, "fifty": 50, "half": 0.5}


def values(text):
    """Numbers of a definition by value: digits, words, ordinals; a percentage also as its fraction."""
    out = {float(n) for n in re.findall(NUM, text)} | {float(n) for n in re.findall(r"\b(\d+)(?:st|nd|rd|th)\b", text)}
    out |= {float(n) / 100 for n in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", text, re.I)}
    return out | {float(WORDS[w]) for w in re.findall(r"[a-z]+", text.lower()) if w in WORDS}


def has(text, number):
    return any(abs(float(n) - number) < 1e-9 for n in re.findall(r"(?<![\w.])(?:\d+\.?\d*|\.\d+)(?![\w])", text))


def flat(sql):
    """SQL without comments, strings, casts and brackets, so that one predicate is one run of text."""
    sql = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S)
    sql = re.sub(r"'(?:[^']|'')*'", " '' ", sql).replace('"', "")
    sql = re.sub(r"::\s*\w+(?:\s+(?:precision|varying))?(?:\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\))?", " ", sql)
    sql = re.sub(r"\bAS\s+(?:double\s+precision|(?:numeric|decimal|varchar|char)\s*\([\d\s,]*\)|\w+)\s*\)", ")", sql, flags=re.I)
    sql = re.sub(r"\bBETWEEN\s+(\S+)\s+AND\s+", r">= \1 <= ", sql, flags=re.I)
    while True:
        new = re.sub(r"\bROUND\s*\(([^()]*?),\s*\d+\s*\)", r"(\1)", sql, flags=re.I)
        new = re.sub(r"(?:\b(?!(?:AND|OR|NOT|WHEN|THEN|ELSE|IN|AS|ON|WHERE|SELECT|FROM|OVER|BY)\b)\w+\s*)?\(([^()]*)\)",
                     lambda m: " " + (m[1] if re.search(r"\b(?:SELECT|WHEN)\b", m[1], re.I) else m[1].replace(",", " ")) + " ", new, flags=re.I)
        if new == sql:
            return sql
        sql = new


CLAUSE = r"\b(?:AND|OR|WHEN|THEN|ELSE|CASE|END|WHERE|SELECT|FROM|JOIN|ON|HAVING|GROUP|ORDER|IIF)\b|,"


def predicates(sql):
    """(text, the column it ends up in) of each comparison."""
    sql, at = flat(sql), 0
    for m in [*re.finditer(CLAUSE, sql, re.I), None]:
        part = sql[at:m.start() if m else len(sql)]
        if re.search(r"[<>=]", part):
            alias = re.search(r"\bAS\s+(\w+)", sql[at:], re.I)
            yield " ".join(part.split()), alias and alias[1]
        at = m.end() if m else at


docs = [(p.relative_to(root), yaml.safe_load(p.read_text())) for p in files if p.suffix != ".md"]
objects, column_objects, reads = {}, {}, {}  # name -> nodes; column -> nodes; column -> columns whose expression reads it
for _, d in docs:
    for n in walk(d):
        if isinstance(n.get("unique_name"), str) and n.get("dataset"):
            for k in {n["unique_name"], n.get("label")} - {None}:
                objects.setdefault(norm(str(k)), []).append(n)
            for c in {n.get("name_column"), n.get("column"), *(n.get("key_columns") or [])} - {None}:
                column_objects.setdefault(c, []).append(n)
    if isinstance(d, dict) and d.get("object_type") == "dataset":
        made = [(c["name"], flat(str(c["sql"]))) for c in d.get("columns") or [] if c.get("sql")]
        made += [(x[1], x[0]) for x in re.findall(r"(.*?)\bAS\s+(\w+)\s*(?=,|\bFROM\b|$)", flat(str(d.get("sql") or "")), re.I | re.S)]
        for name, text in made:
            for w in set(re.findall(r"\w+", text)):
                reads.setdefault(w, set()).add(name)
entry_text = {e["id"]: str(e["definition"]) for e in entries if e["id"] not in withheld}
quotes = sorted({" ".join(q.split()) for q in entry_text.values() if len(q.split()) > 3}, key=len, reverse=True)


def cites_open(nodes, number):
    """One of the objects cites an open entry that states this number itself."""
    cited = {int(m) for n in nodes for m in re.findall(r"bird:kb\.(\d+)", json.dumps(n.get("model_context") or []))}
    return any(number in values(entry_text.get(i, "")) for i in cited)


def column_open(column, number):
    """The same for a column, or for a column built from it."""
    todo, seen = [column], set()
    while todo:
        c = todo.pop()
        if c and c not in seen:
            seen.add(c)
            todo += reads.get(c, ())
    return any(cites_open(column_objects.get(c, []), number) for c in seen)


def named_objects(text):
    """The objects a B6 note lists, longest name first, each name used once."""
    text, out = norm(text), []
    for k in sorted(objects, key=len, reverse=True):
        if k in text:
            out += objects[k]
            text = text.replace(k, " | ")
    return out


texts = []  # (file, node, text) of every description, note and comment-like string
for rel, d in docs:
    for n in walk(d):
        for v in [n.get("description"), *(n["notes"] if isinstance(n.get("notes"), list) else [n.get("notes")])]:
            if isinstance(v, str):
                t = " ".join(v.replace("''", "'").split())
                for q in quotes:
                    t = t.replace(q, " ")
                texts.append((rel, n, t))
notes = [v for _, d in docs for n in walk(d) for v in (n.get("notes") or [] if isinstance(n.get("notes"), list) else []) if isinstance(v, str)]
pairs, unchecked = 0, 0
for e in hidden:
    m = next((m for v in notes for m in [re.search(rf"KB {e['id']}\b.*?is not published; inputs:\s*(.*?)(?:Not in the warehouse:|$)", v, re.S)] if m), None)
    if not m:
        hits.append(("no B6 note", f"KB {e['id']}", "models/"))
        continue
    named = named_objects(m[1])
    if not named and not re.match(r"none\b", m[1], re.I):
        hits.append(("no B6 note", f"KB {e['id']}: its inputs match no object", "models/"))
    cols = {c for n in named for c in {n.get("name_column"), n.get("column")} - {None}}
    found = values(str(e["definition"]))
    numbers = found - {0.0, 1.0, 100.0}  # too common to tell a cutoff from arithmetic
    pairs += len(cols) * len(numbers)
    if named and (not cols or not numbers):
        unchecked += 1
        print(f"  UNCHECKED cutoff of KB {e['id']}: {'no input column' if not cols else 'the number 0, 1 or 100, or none found'}; read it by hand")
    labels = {x for n in named for k in (n["unique_name"], n.get("label")) if k
              for x in (k, re.sub(r"\s*\(.*?\)", "", k), *re.findall(r"\(([A-Z]{2,})\)", k))} | {e["knowledge"]}
    names_re = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(x) for x in sorted(labels, key=len, reverse=True)) + r")(?!\w)", re.I)
    cols_re = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(c) for c in cols) + r")(?!\w)") if cols else None
    for rel, d in docs:
        if not isinstance(d, dict):
            continue
        sqls = [(None, str(d["sql"]))] if d.get("object_type") == "dataset" and d.get("sql") else []
        sqls += [(c.get("name"), str(c["sql"])) for c in d.get("columns") or [] if d.get("object_type") == "dataset" and c.get("sql")]
        for own, sql in sqls:
            for part, alias in predicates(sql) if cols_re else ():
                for x in numbers:
                    if cols_re.search(part) and has(part, x) and not column_open(own or alias, x):
                        hits.append(("input cutoff", f"KB {e['id']}: {part[-80:]} in column {own or alias}", rel))
        if d.get("expression"):
            for part in re.split(CLAUSE, str(d["expression"]), flags=re.I):
                if re.search("[<>=]", part) and names_re.search(part) and any(has(part, x) for x in numbers) and not any(cites_open([d], x) for x in numbers if has(part, x)):
                    hits.append(("input cutoff", f"KB {e['id']}: expression {part.strip()[-80:]}", rel))
    for rel, n, t in texts:
        own = any(n is o for o in named)
        for sentence in re.split(r"(?<=[.;])\s+", t):
            for x in numbers:
                said = any(x in values(c[0]) for c in re.finditer(COMPARE + r"\s*(?:\d+\.?\d*|\.\d+|[a-z]+)(?:\s*%)?", sentence, re.I))
                if said and (own or names_re.search(sentence)) and not cites_open([n], x):
                    hits.append(("input cutoff", f"KB {e['id']}: '{sentence[:90]}'", rel))
hits = list(dict.fromkeys(hits))
print(f"{len(files)} files x {len(masked)} masked phrases, {len(grams)} question six-word runs, {len(ids)} task ids, {len(hidden)} withheld entries, {len(cutoffs)} cutoffs, {pairs} input-cutoff pairs, {unchecked} unchecked")
for h in hits:
    print("  [%s] '%s' in %s" % h)
print(f"LEAK {'FAIL' if hits else 'PASS'} - {len(hits)} hit(s)")
sys.exit(bool(hits))
