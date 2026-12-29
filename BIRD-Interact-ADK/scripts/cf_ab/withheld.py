"""Print each withheld KB entry, its notes in the model, and every published line sharing two or more of its content words."""
import sys, json, glob, os, re, subprocess
R, I = sys.argv[1:3]
kb = {}
for f in glob.glob(I + '/bird-interact-full/*/*_kb.jsonl'):
    for l in open(f): e = json.loads(l); kb[e['id']] = e
stop = set('the a an of to in and or for with by is are be as that this than when where which any from on at its it not into per each both has have more less over under text frac times value values where based used using'.split())
w = lambda t: {x.rstrip('s') for x in re.findall(r'[a-z]{3,}', t.lower())} - stop
ids = [int(x) for x in open(I + '/withheld_ids.txt').read().split()]
files = [f for f in glob.glob(R + '/**/*', recursive=True) if re.search(r'\.(ya?ml|md)$', f) and not re.search(r'/(design|brief|context/profile)/', f)]
for i in ids:
    e = kb[i]; print(f"KB {i} {e['knowledge']} | {e['description']} | {e['definition']}")
    ew = w(e['definition']) - w(e['knowledge']); hits = []
    for f in files:
        for n, l in enumerate(open(f), 1):
            c = ew & w(l)
            if len(c) >= 3 or re.search(rf'KB {i}\b', l): hits.append((len(c), os.path.relpath(f, R), n, sorted(c), l.strip()))
    for h in sorted(hits, key=lambda h: -h[0])[:8]: print('    ', h[1], h[2], h[3], '::', h[4][:230])
