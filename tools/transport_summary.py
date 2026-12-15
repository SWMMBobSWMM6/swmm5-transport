#!/usr/bin/env python3
"""Summarize transport_whatif.py records: python3 transport_summary.py RESULTS.jsonl [OUT.json]"""
import json, math, sys
from collections import Counter

R = [json.loads(l) for l in open(sys.argv[1])]
def f(x):
    try:
        v = float(x); return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None
def ok(r): return r.get('rc') == 0     # SWMM's return code (the report text can name error numbers)
S = dict(models=len(R))
for tag in ('dw', 'kw', 'tr'):
    S[tag + '_finished'] = sum(1 for r in R if ok(r[tag]))
    S[tag + '_timeout'] = sum(1 for r in R if r[tag].get('rc') == 'timeout')
    S[tag + '_crash'] = sum(1 for r in R if isinstance(r[tag].get('rc'), int) and r[tag]['rc'] < 0)
    S[tag + '_errors'] = dict(Counter(str(r[tag].get('rc')) for r in R if not ok(r[tag])).most_common(12))
# --- where the two kinematic methods differ in whether they run
S['tr_only'] = [r['inp'] for r in R if ok(r['tr']) and not ok(r['kw'])][:20]
S['kw_only'] = [r['inp'] for r in R if ok(r['kw']) and not ok(r['tr'])][:40]
S['tr_crashes'] = [(r['inp'], r['tr']['rc']) for r in R if isinstance(r['tr'].get('rc'), int) and r['tr']['rc'] < 0]
# --- all three finished, with inflow
both = [r for r in R if ok(r['dw']) and ok(r['kw']) and ok(r['tr']) and (f(r['dw'].get('ext_in')) or 0) > 0
        and f(r['dw'].get('sys_vol')) and f(r['dw'].get('sys_peak'))]
S['compared'] = len(both)
def band(vals, edges=(1, 5, 10, 25)):
    out = Counter()
    for v in vals:
        if v is None: out['n/a'] += 1; continue
        for e in edges:
            if abs(v) <= e: out['<=%g%%' % e] += 1; break
        else: out['>%g%%' % edges[-1]] += 1
    return dict(out)
for tag in ('dw', 'kw', 'tr'):
    S[tag + '_continuity'] = band([f(r[tag].get('cont')) for r in both])
for tag in ('kw', 'tr'):
    pk = [100 * (f(r[tag].get('sys_peak')) / f(r['dw']['sys_peak']) - 1) if f(r[tag].get('sys_peak')) is not None else None for r in both]
    vo = [100 * (f(r[tag].get('sys_vol')) / f(r['dw']['sys_vol']) - 1) if f(r[tag].get('sys_vol')) is not None else None for r in both]
    S[tag + '_vs_dw_outfall_peak'] = band(pk)
    S[tag + '_vs_dw_outfall_volume'] = band(vo)
    pkv = sorted(x for x in pk if x is not None)
    S[tag + '_vs_dw_peak_median_pct'] = round(pkv[len(pkv) // 2], 2) if pkv else None
# --- head to head: which kinematic method is nearer dynamic wave at the outfalls
closer = Counter()
for r in both:
    d = f(r['dw']['sys_peak'])
    a, b = abs(f(r['kw']['sys_peak']) - d), abs(f(r['tr']['sys_peak']) - d)
    closer['tr' if b < a - 1e-9 else 'kw' if a < b - 1e-9 else 'tie'] += 1
S['peak_nearer_dw'] = dict(closer)
fl = Counter()
for r in both:
    fl['kw_floods'] += (f(r['kw'].get('flood')) or 0) > 0
    fl['tr_floods'] += (f(r['tr'].get('flood')) or 0) > 0
    fl['dw_floods'] += (f(r['dw'].get('flood')) or 0) > 0
S['flooding_models'] = dict(fl)
surs = [r for r in both if 'surNodes=0 ' not in r['tr'].get('tr', 'surNodes=0 ')]
S['tr_models_with_surcharge_storage'] = len(surs)
json.dump(S, open(sys.argv[2], 'w') if len(sys.argv) > 2 else sys.stdout, indent=1)
if len(sys.argv) > 2: print(json.dumps(S, indent=1))
