#!/usr/bin/env python3
"""v1.3.1: KINWAVE with ENVELOPE, v1.3 against v1.3.1, scored against SWMM 4.4H's printed conduit
flows on swmm5-transport's eleven test cases (SWMMBobSWMM6/swmm5-transport, app/data/app-data.json),
with swmm5-transport's TRANSPORT as the check that the series line up.

  python3 tools/envelope_swmm4.py <app-data.json> <swmm5-transport engine> <v1.3 build dir> <v1.3.1 build dir>

Prints, per case and engine, the worst conduit's NSE and peak difference."""
import json, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import outread
D = json.load(open(sys.argv[1])); TR, OLD, NEW = sys.argv[2], sys.argv[3], sys.argv[4]
T = tempfile.mkdtemp()
def run(exe, txt, env):
    for e in ('.inp', '.rpt', '.out'):
        if os.path.exists(os.path.join(T, 'r' + e)): os.remove(os.path.join(T, 'r' + e))
    open(os.path.join(T, 'r.inp'), 'w').write(txt)
    subprocess.run([exe, os.path.join(T, 'r.inp'), os.path.join(T, 'r.rpt'), os.path.join(T, 'r.out')], env=env, capture_output=True)
    return outread.read(os.path.join(T, 'r.out'))
def ser(o, i):
    return list(o['link'](o['links'].index(i), 0)) if i in o['links'] else list(o['node'](o['nodes'].index(i), 4))
def score(sim, ref):
    n = min(len(sim), len(ref)); s, r = sim[:n], ref[:n]; m = sum(r) / n
    den = sum((x - m) ** 2 for x in r)
    return (1 - sum((a - b) ** 2 for a, b in zip(s, r)) / den if den else float('nan')), (max(s) - max(r)) / max(r) * 100
res = []
for c in D['cases']:
    kw = re.sub(r'(?m)^FLOW_ROUTING\s+\S+', 'FLOW_ROUTING         KINWAVE', c['inp'])
    ENV = {'KWSPLIT': '1', 'KWLOOP': '1', 'KWFEATURES': 'ENVELOPE'}
    for lab, exe, txt, env in (('TRANSPORT', TR, c['inp'], {}), ('KW stock', os.path.join(OLD, 'stockseq-musl'), kw, {}),
                               ('ENVELOPE v1.3', os.path.join(OLD, 'kwswmm-musl'), kw, ENV), ('ENVELOPE v1.3.1', os.path.join(NEW, 'kwswmm-musl'), kw, ENV)):
        o = run(exe, txt, env)
        w = min(score(ser(o, l), c['s4'][l]) + (l,) for l in c['printed'])
        res.append(dict(case=c['id'], engine=lab, nse=round(w[0], 4), peak_pct=round(w[1], 2), conduit=w[2]))
        print('%-24s %-16s worst NSE %.4f  peak %+6.2f%% (conduit %s)' % (c['id'], lab, w[0], w[1], w[2]))
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results', 'envelope_swmm4.json'), 'w'), indent=1)
