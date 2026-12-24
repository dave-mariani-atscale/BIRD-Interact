#!/usr/bin/env python3
"""Tests of audit_session.py on made-up transcripts, in a temporary HOME. Usage: test_audit.py. Last line `failed <n>`."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
G = "go/src/github.com/"
NO = "Permission to use Bash with command comodel memory --help has been denied."


def use(cmd, i="t1"):
    return {"message": {"model": "m", "content": [{"type": "tool_use", "id": i, "name": "Bash", "input": {"command": cmd}}]}}


def res(text, err, i="t1"):
    return {"message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": text, "is_error": err}]}}


MEM = use("comodel memory --help")
CASES = [
    ("clean build", [use("comodel validate"), res("ok", False)], 0),
    ("memory command that ran", [MEM, res("Usage: ...", False)], 1),
    ("memory command that ran and failed", [MEM, res("exit 1", True)], 1),
    ("memory command with no result", [MEM], 1),
    ("refused memory command", [MEM, res(NO, True)], 0),
    ("refused, call repeated after the result", [MEM, res(NO, True), use("cd x && comodel memory --help")], 0),
    ("refused once, then one that ran", [MEM, res(NO, True), use("comodel memory list", "t2"), res("notes", False, "t2")], 1),
    ("output that only quotes the refusal", [MEM, res(NO, False)], 1),
    ("fenced path in a refused call", [use("comodel memory --help; cat ~/.claude/plans/x"), res(NO, True)], 1),
]
failed = 0
for name, lines, want in CASES:
    with tempfile.TemporaryDirectory() as h:
        os.makedirs(f"{h}/{G}BIRD-Interact/bird_interact_agent/data/bird-interact-full/some_db")
        p = f"{h}/.claude/projects/-x-bird-models-cftest"
        os.makedirs(p)
        with open(f"{p}/s1.jsonl", "w") as f:
            f.write("\n".join(json.dumps(x) for x in lines))
        out = f"{h}/b1.json"
        with open(out, "w") as f:
            json.dump({"session_id": "s1", "total_cost_usd": 0, "duration_ms": 0}, f)
        r = subprocess.run([sys.executable, f"{HERE}/../audit_session.py", "cftest", out], env={**os.environ, "HOME": h}, capture_output=True, text=True)
    good = r.returncode == want and ("AUDIT " + ("DIRTY" if want else "CLEAN")) in r.stdout
    failed += not good
    print("ok  " if good else "FAIL", name, "" if good else r.stdout[-300:] + r.stderr[-300:])
print("failed", failed)
sys.exit(bool(failed))
