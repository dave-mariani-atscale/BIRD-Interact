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
fresh()
_,l=run(G+'parity_gate.py','--list',T); rows=[];objs=[]
old={(r['object'],r['check']):r for r in csv.DictReader(open(SRC/'context/parity.tsv'),delimiter='\t')}
for ln in l.splitlines():
    if ln.startswith('## '): objs=ln.split(': ',1)[1].split('; ')
    elif ln and ln[0]!='#':
        for o in objs:
            r=dict(old.get((o,ln)) or dict(object=o,check=ln,groups='2',differ='0',model='',warehouse='',result='match'))
            if ln=='values': r['model']=r['warehouse']=str(1000+len(rows))
            elif ln!='total' and not r['result'].startswith('gap: zero'): r['model']='1563362004.5686588'; r['warehouse']='1563362004.5686598'
            r['checksum']='' if ln=='total' or r['result'].startswith('gap: zero') else 'own' if ln=='values' else 'shared'
            rows.append(r)
def par(name,want,f=None):
    rs=[dict(r) for r in rows]
    if f: rs=f(rs) or rs
    with open(T/'context/parity.tsv','w') as h:
        w=csv.DictWriter(h,['object','check','groups','differ','checksum','model','warehouse','result'],delimiter='\t');w.writeheader();w.writerows(rs)
    c,o=run(G+'parity_gate.py',T); ok('parity '+name,c,want,o); return o
def setr(pred,**k):
    def f(rs):
        r=next(r for r in rs if pred(r)); r.update(k)
    return f
avg=lambda r:r['check'].startswith('core_Show:') and r['object'].startswith('Average Episode')
g=lambda r:r['check'].startswith('core_Show:') and r['result']=='match'
print(par('complete record passes',0).strip()[-200:])
par('old record without checksums fails',1,lambda rs:[r.update(model='',warehouse='') for r in rs if r['check']!='total'] and None)
par('one checksum missing',1,setr(g,warehouse=''))
par('own checksum 0.1% off passes',0,setr(avg,model='100.1',warehouse='100',checksum='own'))
par('own count 0.1% off fails',1,setr(g,model='100.1',warehouse='100',checksum='own'))
par('own checksum 1% off fails',1,setr(avg,model='101',warehouse='100',checksum='own'))
def sh(rs):
    for r in [r for r in rs if g(r)][:2]: r.update(model='100.0001',warehouse='100')
par('shared checksum 0.0001% off fails',1,sh)
par('flag line missing',1,lambda rs:[r for r in rs if r['object']!='Episode Rating Band'])
par('NULL keys gap with differing checksum',1,setr(lambda r:'NULL keys' in r['result'],model='5',warehouse='9'))
par('unknown gap',1,setr(g,result='gap: rounding'))
par('fail line',1,setr(g,result='fail'))
par('differ 1',1,setr(g,differ='1'))
def twins(rs):
    for r in [r for r in rs if r['object'].startswith('User Score Disp') and r['check']=='core_Show: Show']: r.update(model='4.20001',warehouse='4.20000',checksum='own')
par('two own checksums that coincide pass',0,twins)
par('values as a gap',1,setr(lambda r:r['check']=='values',result='gap: orphan rows 1'))
par('NaN',1,setr(g,model='NaN',warehouse='NaN'))
par('checksum kind missing',1,setr(g,checksum=''))
par('total of a count 0.1% off',1,setr(lambda r:r['object']=='Clips Total' and r['check']=='total',model='230253'))
def empty(res):
    def f(rs):
        for r in rs:
            if r['check']!='values': r.update(model='',warehouse='',checksum='',groups='2',result=res)
    return f
par('every line a gap without numbers',1,empty('gap: orphan rows 1'))
par('one total a gap without numbers',1,setr(lambda r:r['check']=='total',model='',warehouse='',result='gap: orphan rows 1'))
c,o=run(G+'parity_gate.py'); ok('parity no argument prints usage',(c,'usage' in o),(1,True),o)
n0=l.strip().splitlines()[-1]; p=next(p for p in T.rglob('dimensions/*.yml') if 'Episode Rating Band' in p.read_text())
import re as _re
t=p.read_text(); i=t.index('unique_name: Episode Rating Band'); j=_re.search(r'bird:kb\.\d+',t[i:]); p.write_text(t[:i]+t[i:].replace(j[0],'BIRD:kb.3, '+j[0],1).replace("source: BIRD:kb.3, "+j[0],"source: 'BIRD:kb.3, "+j[0]+"'",1))
_,l2=run(G+'parity_gate.py','--list',T); ok('flag with two sources in one string stays listed',l2.strip().splitlines()[-1],n0,l2); p.write_text(t)
import contextlib,io
ns={};sys.argv=['x','--list',str(T)]
with contextlib.redirect_stdout(io.StringIO()):
    try: exec(compile(open(G+'parity_gate.py').read(),'pg','exec'),ns)
    except SystemExit: pass
def fl(sql,want,ds=None):
    ns['datasets']['q']={'sql':sql} if ds is None else ds
    ok('flag %s %s'%(want,(sql or str(ds))[:78]),bool(ns['is_flag']('q','f')),want)
for s in ["SELECT a, CASE WHEN x>5 THEN 'Yes, high' ELSE 'No' END AS f FROM t","SELECT CASE WHEN city = 'Paris, FR' THEN 1 ELSE 0 END AS f FROM t","SELECT a, CASE WHEN x>5 THEN 'Y' ELSE 'N' END f FROM t",
 "SELECT CASE WHEN x>5 THEN 'H' ELSE CASE WHEN x>2 THEN 'M' ELSE 'L' END END AS f FROM t","SELECT COALESCE(b.band,'Not recorded') AS f FROM (SELECT CASE WHEN x>1 THEN 'a' ELSE 'b' END AS band FROM t) b",
 "SELECT UPPER(b.raw) AS f FROM (SELECT CASE WHEN x>1 THEN 'a' ELSE 'b' END AS raw FROM t) b","SELECT ROW_NUMBER() OVER (ORDER BY x) AS f FROM t","SELECT PERCENT_RANK() OVER (ORDER BY x) AS f FROM t","SELECT WIDTH_BUCKET(x,0,10,5) AS f FROM t",
 "SELECT is_a AND NOT is_b AS f FROM t","SELECT (x > 3) AS f FROM t","SELECT COALESCE(x = 'Y', FALSE) AS f FROM t","SELECT CAST(CASE WHEN x>1 THEN 1 ELSE 0 END AS int) AS f FROM t","SELECT (CASE WHEN x>1 THEN 'a' END)::text AS f FROM t",
 "SELECT b.f FROM (SELECT CASE WHEN x>1 THEN 'a' ELSE 'b' END AS f FROM t) b","SELECT DISTINCT CASE WHEN x>1 THEN NULL ELSE 'b' END AS f FROM t","SELECT CASE WHEN b.band IS NULL THEN 'none' ELSE b.band END AS f FROM (SELECT NTILE(4) OVER (ORDER BY x) AS band FROM t) b","SELECT MAX(CASE WHEN x>1 THEN 1 ELSE 0 END) AS f FROM t"]:
    fl(s,True)
for s in ["SELECT CASE j ->> 'k' WHEN 'x' THEN 'X' ELSE 'Other' END AS f FROM t","SELECT tags @> '[1]' AS f FROM t","SELECT a ->> 'k' = 'x' AS f FROM t","SELECT /* don't */ CASE WHEN x>1 THEN 'a' ELSE 'b' END AS f FROM t","SELECT CASE WHEN x='a -- b' THEN 'a' ELSE 'b' END AS f FROM t",
 "SELECT x ~ '^a' AS f FROM t","SELECT x IS DISTINCT FROM y AS f FROM t","SELECT x SIMILAR TO 'a' AS f FROM t","SELECT NTILE(4) OVER w AS f FROM t WINDOW w AS (ORDER BY x)","SELECT CASE WHEN x>1 THEN ('Yes') ELSE ('No') END AS f FROM t"]:
    fl(s,True)
for s in ["SELECT qty * CASE WHEN j ->> 'unit' = 'kg' THEN 1000 ELSE 1 END AS f FROM t","SELECT j -> 'a' ->> 'b' AS f FROM t","SELECT CASE WHEN x>1 THEN ROUND(5) ELSE y END AS f FROM t"]:
    fl(s,False)
for s in ["SELECT qty * CASE WHEN unit='kg' THEN 1000 ELSE 1 END AS f FROM t","SELECT c.genre #>> '{a}' AS f FROM t","SELECT tags @> '[1]' AS g, x AS f FROM t","SELECT MAX(v) FILTER (WHERE rn = 1) AS f FROM t","SELECT (SELECT MAX(y) FROM u WHERE u.id = t.id) AS f FROM t",
 "SELECT CASE WHEN x='' THEN NULL ELSE x END AS f FROM t","SELECT CASE WHEN x='' THEN 'none' ELSE x END AS f FROM t","SELECT a->>'b' AS f FROM t","SELECT SUM(CASE WHEN x>1 THEN 1 ELSE 0 END) AS f FROM t","SELECT 'x' AS f FROM t","SELECT CAST(a->>'n' AS NUMERIC) AS f FROM t","SELECT f AS f FROM t","SELECT g AS f, f AS g FROM t"]:
    fl(s,False)
fl(None,True,{'columns':[{'name':'f','sql':"CASE WHEN x>1 THEN 'a' ELSE 'b' END"}]})
fl(None,True,{'columns':[{'name':'f','sql':'raw'}],'sql':"SELECT x > 1 AS raw FROM t"})
fl(None,False,{'columns':[{'name':'f','sql':'f'}],'sql':"SELECT x AS f FROM t"})
fl(None,True,{'columns':[{'name':'f','sql':'UPPER(f)'}],'sql':"SELECT CASE WHEN x>1 THEN 'a' ELSE 'b' END AS f FROM t"})
shutil.rmtree(T); shutil.rmtree(G); print('failed',bad); sys.exit(bool(bad))
