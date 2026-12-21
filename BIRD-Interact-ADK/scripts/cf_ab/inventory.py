#!/usr/bin/env python3
"""Inventory of one SML project folder: datasets, dims, metrics, calcs, relationships, model notes. Usage: inventory.py <dir>"""
import sys, glob, yaml, os
d = sys.argv[1]
def load(p): return yaml.safe_load(open(p))
out = {}
for kind in ['datasets', 'dimensions', 'metrics', 'calculations']:
    out[kind] = sorted(load(f)['unique_name'] for f in glob.glob(f'{d}/{kind}/*.yml'))
m = load(glob.glob(f'{d}/models/*.yml')[0])
out['relationships'] = sorted(f"{r['from']['dataset']}.{r['from'].get('join_columns')} -> {r['to'].get('dimension')}" for r in m.get('relationships', []))
out['model_dimensions'] = sorted(m.get('dimensions', []) or [])
out['attrs'] = sorted(a['unique_name'] for f in glob.glob(f'{d}/dimensions/*.yml') for a in (load(f).get('level_attributes') or []))
out['qds'] = sorted(x['unique_name'] for f in glob.glob(f'{d}/datasets/*.yml') for x in [load(f)] if 'sql' in x)
for k, v in out.items(): print(f'## {k} ({len(v)})'); [print('  ', i) for i in v]
