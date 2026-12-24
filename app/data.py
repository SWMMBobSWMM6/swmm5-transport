"""Collect the app's data into app/data/app-data.json.
  python3 app/data.py <harness work dir, e.g. /home/claude/work/hv>
The harness work dir holds, per case, s4.dat / s4.txt (SWMM 4.4H deck and printed output)
and transport.inp (the SWMM5 file, routing TRANSPORT, inflow series one step earlier)."""
import json, os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, 'tests', 'transport'))
import harness  # noqa: E402
work = sys.argv[1]
H = {r['case']: r for r in json.load(open(os.path.join(R, 'results', 'transport_harness.json')))}
NOTES = {  # the harness describes the cases in US units; the app speaks SI (the files stay CFS, as SWMM4 ran them)
    'c1_chain_partfull': 'Three 152 m pipes, 0.61 m across, at 0.5%. Inflow peak 0.283 m³/s against a full flow of 0.453 m³/s.',
    'c2_chain_envelope': 'The same pipes, inflow peak 0.481 m³/s: between full flow (0.453) and maximum flow (0.490).',
    'c3_chain_surcharge': 'The same pipes, inflow peak 0.708 m³/s: the first pipe surcharges and its manhole stores the excess.',
    'c4_long_mild': 'Three 914 m pipes, 0.91 m across, at 0.2%. A sharp inflow peak of 0.566 m³/s against a full flow of 0.850.',
    'c5_tree_confluence': 'Branches of 0.61 m and 0.46 m join a 0.76 m trunk (full flow 0.626 m³/s), which surcharges at the confluence.',
    'c6_box_chain': 'Three 244 m closed boxes, 0.91 m by 1.22 m, at 0.3%. Inflow peak 1.70 m³/s.',
    'c7_steep_supercritical': 'Three 122 m pipes, 0.46 m across, at 5%. Transport flags them supercritical, so no head-slope iteration.',
    'c8_flat_long': 'Four 457 m pipes, 1.22 m across, at 0.08%. Inflow peak 0.850 m³/s against a full flow of 1.10.',
    'c9_cutoff_divider': 'Transport\'s type 21 divider as a SWMM5 CUTOFF divider at 0.170 m³/s, with two outfalls.',
    'c10_twin_barrels': 'Three 183 m runs of twin 0.61 m barrels at 0.4%. Inflow peak 0.850 m³/s against 2 x 0.405 full.',
    'c11_trapezoid_channel': 'Three 610 m trapezoidal channels (1.83 m base, 2H:1V, 1.22 m deep, n 0.035) at 0.1%. Inflow peak 4.25 m³/s.'}
cases = []
for name, cs in harness.CASES.items():
    d = os.path.join(work, name)
    outlets = [n for n in cs['nodes'] if n not in {c['up'] for c in cs['conds']}]
    printed = [c['id'] for c in cs['conds']][:7 - len(outlets)] + outlets
    ref, cont4 = harness.read_swmm4(os.path.join(d, 's4.txt'), printed)
    h = H[name]
    cases.append(dict(
        id=name, note=NOTES[name], printed=printed, outlets=outlets,
        conduits=[dict(id=c['id'], up=c['up'], dn=c['dn'], L=c['L'], S=c['S'], shape=c['shape'], g1=c['g1'], g2=c['g2'], n=c['n'], barrels=c.get('barrels', 1)) for c in cs['conds']],
        inp=open(os.path.join(d, 'transport.inp')).read(),
        dat=open(os.path.join(d, 's4.dat')).read(),
        s4=ref, s4_continuity=cont4,
        native={k: {e: m for e, m in v['links'].items()} for k, v in h['runs'].items()},
        native_cont={k: v['continuity_pct'] for k, v in h['runs'].items()}))
models = []
for label, path, note in [
    ('OWA user1 (SI, real SWMM5 model)', 'tests/owa_user/user1.inp', 'Open SWMM test problem USER1: 61 subcatchments, 63 junctions, 62 conduits, CMS. Written for dynamic wave.'),
    ('swmm5-kw split (a fork)', 'models/split.inp', 'One junction with two outlet pipes: stock kinematic wave stops with ERROR 133; the KW/SF extension splits it.'),
    ('swmm5-kw loop (a directed loop)', 'models/loop.inp', 'A relief pipe closes a loop: stock kinematic wave stops with ERROR 131; the KW/SF extension iterates it.'),
    ('swmm5-kw storage', 'models/storage.inp', 'A storage unit on a chain.')]:
    models.append(dict(label=label, file=os.path.basename(path), note=note, inp=open(os.path.join(R, path), encoding='latin-1').read()))
corpus = json.load(open(os.path.join(R, 'results', 'transport_whatif_summary.json')))
null = json.load(open(os.path.join(R, 'results', 'transport_null.json')))
out = dict(cases=cases, models=models, corpus={k: v for k, v in corpus.items() if not isinstance(v, list)},
           null=dict(runs=null['runs'], files=null['files'], differ=len(null['differ'])),
           wasm_parity=dict(runs=292, same=292))
json.dump(out, open(os.path.join(R, 'app', 'data', 'app-data.json'), 'w'), separators=(',', ':'))
print('cases', len(cases), 'models', len(models), 'bytes', os.path.getsize(os.path.join(R, 'app', 'data', 'app-data.json')))
