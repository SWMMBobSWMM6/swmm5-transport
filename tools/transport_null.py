"""Null-effect gate for swmm5-transport: with Transport off, the engine must
write the same .out bytes (and the same .rpt, clock lines aside) as the
swmm5-kw v1.3.1 engine it was built on, for every network, routing method and
KW/SF setting tried.

  python3 tools/transport_null.py <kw v1.3.1 kwswmm> <trswmm> <out.json> [dirs...]
"""
import glob, hashlib, json, os, subprocess, sys, tempfile

kw, tr, outp = sys.argv[1:4]
dirs = sys.argv[4:] or ['models', 'tests']
files = sorted({f for d in dirs for f in glob.glob(os.path.join(d, '**', '*.inp'), recursive=True)})
MODES = [dict(), dict(KWSPLIT='1', KWLOOP='1'), dict(KWSPLIT='3', KWLOOP='1', KWREVERSE='1'),
         dict(KWSPLIT='1', KWLOOP='1', KWFEATURES='STRICT_KW,KW_STORAGE,ENVELOPE')]

def run(exe, inp, env, d):
    rpt, out = os.path.join(d, 'r.rpt'), os.path.join(d, 'r.out')
    for p in (rpt, out):
        if os.path.exists(p): os.remove(p)
    e = dict(os.environ); e.update(env)
    try:
        subprocess.run([exe, inp, rpt, out], env=e, capture_output=True, timeout=300, cwd=os.path.dirname(inp))
    except subprocess.TimeoutExpired:
        return 'timeout', 'timeout'
    h = hashlib.sha256(open(out, 'rb').read()).hexdigest() if os.path.exists(out) else 'none'
    lines = [l for l in open(rpt, encoding='latin-1').read().split('\n')
             if 'Analysis begun' not in l and 'Analysis ended' not in l and 'Total elapsed' not in l] if os.path.exists(rpt) else []
    return h, hashlib.sha256('\n'.join(lines).encode()).hexdigest()

res = []
with tempfile.TemporaryDirectory() as d:
    for f in files:
        f = os.path.abspath(f)
        for m in MODES:
            a = run(kw, f, m, d); b = run(tr, f, m, d)
            res.append(dict(file=os.path.relpath(f), mode=m, out_same=a[0] == b[0], rpt_same=a[1] == b[1]))
bad = [r for r in res if not (r['out_same'] and r['rpt_same'])]
json.dump(dict(runs=len(res), files=len(files), differ=bad), open(outp, 'w'), indent=1)
print('null effect: %d runs on %d networks, %d differ' % (len(res), len(files), len(bad)))
for r in bad[:20]: print('  DIFF', r)
