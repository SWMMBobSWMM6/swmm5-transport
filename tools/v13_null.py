#!/usr/bin/env python3
"""Gate for engine v1.3: with no v1.3 option set, every output is the v1.2 output.

  python3 tools/v13_null.py <v1.2 build dir> <v1.3 build dir> [--quick]

Runs kwswmm-musl from both builds on every shipped network (models/, tests/fanout,
tests/regulators, tests/findings, tests/owa_user), each under KINWAVE and STEADY (dynamic
wave decks also as written), in seven settings of split, loop and reverse. Compares the .out
files byte for byte and the .rpt files line for line, ignoring the clock lines and the one
line that names the extension version. Also runs every setting with KWFEATURES=0 given
explicitly, which must change nothing either. Writes results/v13_null.json.
"""
import json, os, re, subprocess, sys, tempfile, glob, hashlib
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
A, B = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); QUICK = '--quick' in sys.argv
nets = sorted(glob.glob(os.path.join(R, 'models', '*.inp')))
for d in ('fanout', 'regulators', 'findings', 'owa_user'):
    nets += sorted(glob.glob(os.path.join(R, 'tests', d, '*.inp')))
MODES = ['000', '110', '111', '210', '211', '310', '311']
CLOCK = re.compile(r'Analysis begun on|Analysis ended on|Total elapsed time|KW/SF extension v1\.\d')
def rpt(p):
    return [l for l in open(p, encoding='latin-1').read().splitlines() if not CLOCK.search(l)]
def run(exe, f, env, tag, td):
    r, o = os.path.join(td, tag + '.rpt'), os.path.join(td, tag + '.out')
    for x in (r, o):
        if os.path.exists(x): os.remove(x)
    p = subprocess.run([exe, f, r, o], env=env, capture_output=True, text=True, timeout=900)
    out = open(o, 'rb').read() if os.path.exists(o) else b''
    return p.stdout.strip(), (rpt(r) if os.path.exists(r) else []), out
td = tempfile.mkdtemp(); rows = []; runs = diffs = 0
for f in nets:
    src = open(f, encoding='latin-1').read()
    m = re.search(r'(?m)^FLOW_ROUTING\s+(\S+)', src); meth0 = m.group(1).upper() if m else 'KINWAVE'
    meths = ['KINWAVE', 'STEADY'] + (['DYNWAVE'] if meth0 == 'DYNWAVE' else [])
    if QUICK and 'owa_user' in f: meths = ['KINWAVE']
    for meth in meths:
        fi = os.path.join(td, 'm.inp')
        open(fi, 'w', encoding='latin-1').write(re.sub(r'(?m)^FLOW_ROUTING\s+\S+', 'FLOW_ROUTING ' + meth, src) if m else src)
        for md in (['111'] if meth == 'DYNWAVE' else MODES):
            for extra in ({}, {'KWFEATURES': '0'}):
                env = {'KWSPLIT': md[0], 'KWLOOP': md[1], 'KWREVERSE': md[2]}; env.update(extra)
                sa, ra, oa = run(os.path.join(A, 'kwswmm-musl'), fi, env, 'a', td)
                sb, rb, ob = run(os.path.join(B, 'kwswmm-musl'), fi, env, 'b', td)
                runs += 1; same = (oa == ob and ra == rb and sa.split('\n')[0] == sb.split('\n')[0])
                if not same:
                    diffs += 1
                    first = next((i for i, (x, y) in enumerate(zip(ra, rb)) if x != y), None)
                    rows.append({'net': os.path.relpath(f, R), 'routing': meth, 'mode': md, 'features0': bool(extra),
                                 'out_same': oa == ob, 'rpt_same': ra == rb, 'stats_a': sa, 'stats_b': sb,
                                 'first_rpt_diff': None if first is None else [ra[first], rb[first]]})
res = {'v12': A, 'v13': B, 'networks': len(nets), 'runs': runs, 'differences': diffs, 'rows': rows}
os.makedirs(os.path.join(R, 'results'), exist_ok=True)
json.dump(res, open(os.path.join(R, 'results', 'v13_null.json'), 'w'), indent=1)
print(f'v1.3 null gate: {runs} run pairs on {len(nets)} networks, {diffs} differences')
for r in rows[:20]: print(r)
