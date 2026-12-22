#!/usr/bin/env python3
"""The A10 gate (bird-models-v12 masked_threshold_gate.py, unchanged), blind to verbatim quotes of open KB entries.

An entry that is not withheld may be quoted in full (bird B5). A10 fails such a quote when it names a withheld entry
near a number of its own ("at least 20% higher at a <withheld> circuit"). Every other text is judged as before.
Usage: a10_gate.py <folder of masked_threshold_gate.py> <withheld_ids.txt> --model-dir DIR --brief BRIEF --kb KB
"""
import json
import sys

folder, withheld = sys.argv[1:3]
del sys.argv[1:3]
sys.path.insert(0, folder)
sys.dont_write_bytecode = True
import masked_threshold_gate as gate  # noqa: E402

ids = {int(x) for x in open(withheld).read().split()}
kb = [json.loads(ln) for ln in open(sys.argv[sys.argv.index("--kb") + 1]) if ln.strip()]
quotes = sorted((" ".join(str(e["definition"]).split()) for e in kb if e["id"] not in ids), key=len, reverse=True)
quotes = [q for q in quotes if len(q.split()) > 5]
published = gate.published_text


def without_open_quotes(model_dir):
    out = []
    for name, d in published(model_dir):
        d = d.replace("''", "'").replace('\\"', '"').replace("\\\\", "\\")
        for q in quotes:
            d = d.replace(q, " [KB quote] ")
        out.append((name, d))
    return out


gate.published_text = without_open_quotes
sys.exit(gate.main())
