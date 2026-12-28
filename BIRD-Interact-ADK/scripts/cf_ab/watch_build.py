#!/usr/bin/env python3
"""Read a running fenced build's transcripts and say whether to stop it. No LLM call.

Usage: watch_build.py <arm> [max_errors]     exit 0 = go on, exit 1 = stop the build
Stops on a failed tool call that names the stack (server, CLI, engine) and not the model, or on more failed
tool calls than max_errors (default 50; the five test builds had 11 to 35).
"""
import glob, json, pathlib, re, sys
arm, cap = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 50
P = pathlib.Path.home() / '.claude/projects' / f'-Users-{pathlib.Path.home().name}-go-src-github-com-diannewood-bird-models-cf{arm}'
STACK = re.compile(r'COMODEL_NOT_ENABLED|CANARY_UNREACHABLE|cmdx-venv/lib|atscale_comodel/|Internal Server Error|\b50[0234]\b.{0,40}(error|gateway|unavailable)'
                   r'|Connection refused|MCP error|No such tool available: mcp__|No such command|ModuleNotFoundError|not authenticated|401 Unauthorized', re.I)
n = err = 0; hits = []
for f in glob.glob(str(P / '**/*.jsonl'), recursive=True):
    for line in open(f):
        try: c = json.loads(line).get('message', {}).get('content')
        except ValueError: continue
        for b in c if isinstance(c, list) else []:
            if b.get('type') != 'tool_result': continue
            n += 1
            if not b.get('is_error'): continue
            err += 1; t = b.get('content'); t = t if isinstance(t, str) else json.dumps(t)
            m = STACK.search(t)
            if m: hits.append(m.group(0) + ' :: ' + t[max(0, m.start() - 80):m.start() + 160].replace('\n', ' '))
print(f'tool results {n}, failed {err} (cap {cap}), stack hits {len(hits)}')
for h in hits[:5]: print('  ' + h)
if hits or err > cap: print('STOP'); sys.exit(1)
print('GO ON')
