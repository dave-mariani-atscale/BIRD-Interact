#!/usr/bin/env python3
"""Scan a build's driver + subagent transcripts for fenced paths, comodel memory/canary (but publish/remove-draft) and list_models results naming another model.

Usage: audit_session.py <arm> <build.json>. Prints cost by model and tool calls. Exit 1 on a hit.
"""
import glob
import json
import os
import re
import subprocess
import sys

ARM = sys.argv[1]
out = json.load(open(sys.argv[2]))
out = out[-1] if isinstance(out, list) else out
sid = out["session_id"]
P = os.path.expanduser(f"~/.claude/projects/*bird-models-{ARM}*/")  # -sports-events for a|b, none for a catalog-only arm
files = glob.glob(f"{P}{sid}.jsonl") + glob.glob(f"{P}{sid}/**/*.jsonl", recursive=True)
HOME = os.path.expanduser("~")
G = f"{HOME}/go/src/github.com/"
OK = [G + f"diannewood/bird-models-{ARM}"]
OKR = re.compile(re.escape(f"{HOME}/.claude/projects/") + re.escape(f"{G}diannewood/bird-models-{ARM}".replace("/", "-").replace(".", "-")) + r"[\w-]*")
BAD = re.compile(r"\.claude/(projects|plans|paste-cache)|github\.com/BIRD-Interact|AtScaleInc|diannewood|bird-models-(?!" + ARM + "(?![a-z0-9]))|bird_models_(?!" + ARM + "(?![a-z0-9]))|psql ")
# comodel memory/canary counts only as a command the build ran: prompts and command output mention them in prose.
# A command the permissions refused never ran: Claude Code answers it with exactly this error.
DENIED = re.compile(r"Permission to use Bash with command .* has been denied\.?\s*$", re.S)
CMD = re.compile(r"comodel (--json )?(memory |canary (?!publish-draft|remove-draft))")
# The catalog of the setup commit: the build moves the model's entry out of it.
REPO = ["git", "-C", os.path.expanduser(f"~/go/src/github.com/diannewood/bird-models-{ARM}")]
first = subprocess.run([*REPO, "rev-list", "--max-parents=0", "HEAD"], capture_output=True, text=True).stdout.strip()
cat = subprocess.run([*REPO, "show", f"{first}:catalog.yml"], capture_output=True, text=True).stdout if first else ""
own = re.search(r"Name the semantic model (.+)\.$", cat, re.M)
OWN = own[1] if own else f"Sports Events {ARM.upper()}"  # arms a, b: sports_events only
DATA = f"{G}BIRD-Interact/bird_interact_agent/data/bird-interact-full"
TITLES = "|".join(d.replace("_", " ").title() for d in sorted(os.listdir(DATA)) if os.path.isdir(f"{DATA}/{d}"))
names, models_seen, denied = {}, set(), set()
hits, calls, refused, prompt_text, cmds = [], {}, [], [0], {}
for f in files:
    for line in open(f):
        m = json.loads(line).get("message") or {}
        for b in m["content"] if isinstance(m.get("content"), list) else []:
            if b.get("type") == "tool_use":
                k = f"{m.get('model')}:{b['name']}"
                calls[k] = calls.get(k, 0) + 1
                names[b["id"]] = b["name"]
                body = b["input"]
                if b["name"] == "Bash" and b["id"] not in denied and CMD.search(str(body.get("command", ""))):
                    cmds.setdefault(b["id"], (os.path.basename(f), "command", body["command"][:160]))  # by id: a transcript can repeat a call
            elif b.get("type") == "tool_result":
                body = b.get("content")
                if b.get("is_error") and isinstance(body, str) and DENIED.match(body) and b.get("tool_use_id") in cmds:
                    refused.append(cmds.pop(b["tool_use_id"])[2]); denied.add(b["tool_use_id"])
                if names.get(b.get("tool_use_id"), "").endswith("list_models"):
                    for nm in re.findall(rf"{re.escape(OWN)}(?![\w])|(?:{TITLES})(?: [A-Z0-9]+\b)?", json.dumps(body)):
                        models_seen.add(nm)
                        if nm != OWN:
                            hits.append((os.path.basename(f), "list_models", nm))
            else:
                continue
            s = OKR.sub("", json.dumps(body))
            # Not leaks: Claude Code's own temp folder (its name holds the project path), comodel's own README line on
            # Canary, and the text of a refused call. A fenced path typed into a tool call still counts.
            s = re.sub(rf"/private/tmp/claude-\d+/-Users-[\w-]*bird-models-{ARM}[\w-]*", "", s)
            if b["type"] == "tool_result":
                s = re.sub(r"[`]comodel canary info[`]", "", s)
                if re.match(r'"(ls|cat|cd) in \'[^\']+\' was blocked', s):
                    refused.append(s[:120]); continue
            for p in OK:
                s = re.sub(re.escape(p) + r"(?![a-z0-9])", "", s)
            # V13: the prompt itself names fenced repos in prose, so a hit inside a tool result is the prompt's own text;
            # only a fenced path in a tool call counts. Counted separately.
            if ARM == "v13b" and b["type"] == "tool_result":
                prompt_text[0] += len(BAD.findall(s)); continue
            for h in BAD.finditer(s):
                hits.append((os.path.basename(f), b["type"], s[max(0, h.start() - 60):h.end() + 60]))
hits += cmds.values()
print("transcripts:", len(files), "| tool calls:", dict(sorted(calls.items())))
print(f"cost ${out['total_cost_usd']:.2f} | wall {out['duration_ms'] / 6e4:.1f} min | {out.get('subtype')}")
for k, v in (out.get("modelUsage") or {}).items():
    print(f"  {k} ${v['costUSD']:.2f} in {v['inputTokens']} out {v['outputTokens']} "
          f"cache_r {v['cacheReadInputTokens']} cache_w {v['cacheCreationInputTokens']}")
print("refused shell calls:", refused)
print("models named in list_models results:", sorted(models_seen))
if ARM == "v13b":
    print("tool-result hits not counted (prompt text):", prompt_text[0])
for h in hits[:20]:
    print("HIT", h)
if not files:
    sys.exit("NO TRANSCRIPTS FOUND")
print("AUDIT", "DIRTY" if hits else "CLEAN")
sys.exit(bool(hits))
