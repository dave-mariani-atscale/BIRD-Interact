import sys, glob, yaml
R = sys.argv[1]
for p in sorted(glob.glob(R + '/dimensions/*.yml')):
    d = yaml.safe_load(open(p)); keys = {a['unique_name']: a.get('key_columns') or a.get('shared_degenerate_columns') or 'NONE' for a in d.get('level_attributes') or []}
    for h in d.get('hierarchies') or []:
        print(d['unique_name'], '| levels:', [(l['unique_name'], keys.get(l['unique_name'])) for l in h['levels']])
        for l in h['levels']:
            for s in l.get('secondary_attributes') or []:
                if len(s.get('key_columns') or []) > 1: print('   compound attribute key:', s['unique_name'], s['key_columns'])
print('-- relationships')
for p in glob.glob(R + '/models/*.yml') + sorted(glob.glob(R + '/dimensions/*.yml')):
    for r in yaml.safe_load(open(p)).get('relationships') or []:
        print('  ', r['from'].get('dataset'), r['from'].get('join_columns'), '->', r['to'])
