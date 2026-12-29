"""close.py <arm> <database> <ok|failed> <resumes> <note>: commit the model repo locally, append the ledger row, and put an ok model into the single repo."""
import glob, json, os, re, subprocess, sys
arm, db, res, resumes, note = sys.argv[1:6]
R = os.path.expanduser(f'~/go/src/github.com/diannewood/bird-models-cf{arm}')
g = lambda *a: subprocess.run(['git', '-C', R, *a], check=True, capture_output=True, text=True).stdout.strip()
cat = g('show', g('rev-list', '--max-parents=0', 'HEAD') + ':catalog.yml')  # as set up: the build moves the model's entry
name = re.search(r'Name the semantic model (.*?)\.\s*$', cat, re.M).group(1); sheets = re.search(r'/bird#(\w+)', cat).group(1)
g('add', '-A')
if g('status', '--porcelain'):
    g('commit', '-qm', f'Build {name} from the warehouse and bird sheets at {sheets}\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>')
W = f'results/cf{arm}'
files = sorted(f for f in glob.glob(f'{W}/cf{arm}.*.json') if re.search(r'\.(b1|r\d)\.json$', f))
cost, mins = {}, 0
for f in files:
    j = json.load(open(f)); mins += j['duration_ms'] / 60000
    for m, u in j['modelUsage'].items(): cost[m] = cost.get(m, 0) + u['costUSD']
logs = ''.join(open(f).read() for f in sorted(glob.glob(f'{W}/[br][0-9].log')))
par = (re.findall(r'(\d+) required lines', logs) or ['?'])[-1]
leak = sorted(glob.glob(f'{W}/*.leak.txt'), key=os.path.getmtime)
unch = sum('UNCHECKED' in l for l in open(leak[-1])) if leak else '?'
row = [arm, db, res, ' '.join(f"{m.split('-')[1]}={c:.2f}" for m, c in sorted(cost.items())) + f' total={sum(cost.values()):.2f}',
       f'{mins:.1f}', resumes, par, str(unch), g('rev-parse', '--short', 'HEAD'), ' '.join(note.split())]
L = 'results/cf8batch/ledger.tsv'
new = not os.path.exists(L)
with open(L, 'a') as h:
    if new: h.write('\t'.join('arm database result cost_usd minutes resumes parity_lines unchecked model_commit note'.split()) + '\n')
    h.write('\t'.join(row) + '\n')
print('\t'.join(row)); print(g('show', '--stat', '--oneline', 'HEAD').splitlines()[-1]); print('status:', g('status', '--short') or 'clean')
if res == 'ok': sys.exit(subprocess.run([os.path.dirname(os.path.abspath(__file__)) + '/cf8_import.py', arm]).returncode)
