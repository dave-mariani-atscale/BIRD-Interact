import subprocess,shutil,pathlib,csv,os,sys
H=pathlib.Path.home(); G='gates_'+sys.argv[1]+'/'
# The scripts under test come from the sheets checkout (SHEETS=<dir> for another one). Run from a temp folder.
SHEETS=pathlib.Path(os.environ.get('SHEETS') or H/'go/src/github.com/semanticdatalayer/sml-contextflows'); os.makedirs(G,exist_ok=True)
for md,py in (('bird/bird-leakage.md','leak_gate.py'),('warehouse/parity-check.md','parity_gate.py')):
    pathlib.Path(G+py).write_text((SHEETS/md).read_text().split('\n```python\n',1)[1].split('\n```\n',1)[0]+'\n')
SRC=H/'go/src/github.com/diannewood/bird-models-cf5hulu'; I=H/'.cache/bc3/inputs-cf5hulu'; T=pathlib.Path('t_'+sys.argv[1]); bad=0
def run(*a):
    p=subprocess.run([sys.executable,*map(str,a)],capture_output=True,text=True); return p.returncode,p.stdout+p.stderr
def fresh():
    shutil.rmtree(T,ignore_errors=True); shutil.copytree(SRC,T,ignore=shutil.ignore_patterns('.git','.claude'))
def ok(name,got,want,out=''):
    global bad
    good=got==want; bad+=not good; print('ok  ' if good else 'BAD ',name,'' if good else out[-600:])
def leak(name,want,edit=None,needle=''):
    fresh()
    if edit: edit()
    c,o=run(G+'leak_gate.py','--model-dir',T,'--kb',I/'bird-interact-full/hulushows/hulushows_kb.jsonl','--withheld',I/'withheld_ids.txt'); ok('leak '+name,(c,needle in o),(want,True),o)
tier=T/'dimensions/Subscription Tier.yml'
def rep(p,a,b):
    def f():
        t=p.read_text(); assert a in t,a; p.write_text(t.replace(a,b,1))
    return f
leak('cf5hulu as built fails',1,None,'viewing plan')
clean=rep(tier,', viewing plan','')
leak('synonym removed passes',0,clean)
def both(*fs): return lambda:[f() for f in fs]
leak('plural and hyphen',1,both(clean,rep(tier,'Tier, access level','Tier, Viewing-Plans')),'viewing plan')
leak('column meaning words pass',0,both(clean,rep(tier,'Tier, access level','Tier, subscription tier, availability level')))
leak('in a README',1,both(clean,lambda:(T/'README.md').write_text('A show has a viewing plan.')),'viewing plan')
leak('in a yaml comment',1,both(clean,lambda:tier.write_text(tier.read_text()+'\n# one viewing plan each\n')),'viewing plan')
leak('withheld name alone is allowed',0,both(clean,rep(T/'models/Hulu Shows CF5.yml','Seven facts:',"'Multi-Tier Syndication' is not published. Seven facts:")))
leak('reviewer: ordinary words pass',0,both(clean,rep(tier,'Tier, access level','A show listed in at least one tier, across multiple tiers, in three different ones. Tier')))
leak('reversed order',1,both(clean,rep(tier,'Tier, access level','Tier, plan viewing')),'plan viewing')
leak('withheld name as synonym',1,both(clean,rep(tier,'level_attributes:\n  - unique_name: Tier Type','level_attributes:\n  - unique_name: Tier Type\n    synonyms: [Multi-Tier Syndication]')),'synonym')
leak('B6 count of missing inputs',0,both(clean,rep(T/'models/Hulu Shows CF5.yml','inputs: Film Clips, Film Clip Volume.','inputs: Film Clips, Film Clip Volume. Not in the warehouse: 1')))
# From the review of 12-23
model=T/'models/Hulu Shows CF5.yml'; cat=T/'catalog.yml'; H1='level_attributes:\n  - unique_name: Tier Type'
def attr(line): return both(clean,rep(tier,H1,H1+'\n    '+line))
def write(p,s): return lambda:(p.parent.mkdir(parents=True,exist_ok=True),p.write_text(s))
def append(p,s): return lambda:p.write_text(p.read_text()+s)
secret=(I/'withheld_ids.txt').read_text().split()[0]
leak('nested design folder is read',1,both(clean,write(T/'dimensions/design/X.yml','label: Viewing Plan\n')),'viewing plan')
leak('top design folder is not read',0,both(clean,write(T/'design/X.yml','label: Viewing Plan\n')))
leak('catalog description',1,both(clean,append(cat,'\ndescription: The viewing plan catalog.\n')),'viewing plan')
leak('catalog instruction is exempt',0,both(clean,append(cat,'\nx:\n  instruction: The viewing plan.\n')))
leak('withheld name as folder',1,attr('folder: Multi-Tier Syndication'),'folder')
leak('withheld name as plural synonym',1,attr('synonyms: [Multi-Tier Syndications]'),'synonym')
leak('withheld name in a synonym with brackets',1,attr('synonyms: [Tier (Multi-Tier Syndication)]'),'synonym')
for s in ("'bird:kb.%s (inputs)'","'BIRD:KB.%s'","'bird:kb.3, bird:kb.%s'","['bird:kb.%s']"): leak('withheld source '+s,1,attr('x: [{source: '+s%secret+'}]'),'withheld entry')
leak('two sentences',0,both(clean,append(T/'README.md','\n\nA level for viewing. Plan details follow.\n\n| viewing | plan |\n')) if (SRC/'README.md').exists() else both(clean,write(T/'README.md','A level for viewing. Plan details follow.\n\n| viewing | plan |\n')))
leak('comment without a space',1,both(clean,append(tier,'\n#viewing plan\n')),'viewing plan')
def cannot(name,want,needle,kb=I/'bird-interact-full/hulushows/hulushows_kb.jsonl',ids=None,mod=T):
    p=pathlib.Path(G+'ids.txt'); p.write_text(ids or ''); c,o=run(G+'leak_gate.py','--model-dir',mod,'--kb',kb,'--withheld',p,'--brief',I/'brief/task_brief.json'); ok('leak '+name,(c,needle in o),(want,True),o)
fresh(); clean()
cannot('no withheld ids is said',0,'NO WITHHELD IDS')
cannot('ids file is not numbers',1,'CANNOT RUN',ids='26 # note')
cannot('KB missing',1,'CANNOT RUN',kb='none.jsonl',ids=secret)
cannot('no model files',1,'CANNOT RUN',ids=secret,mod='none')
shutil.rmtree(T); shutil.rmtree(G); print('failed',bad); sys.exit(bool(bad))
