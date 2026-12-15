#!/usr/bin/env python3
"""What each v1.3 option does, measured. Writes results/v13_features.json and .md.

  python3 tools/v13_features.py <build dir>

Uses kwswmm-musl (the build the wasm matches) and stockseq-musl (stock EPA 5.2.4) from the
build directory, the networks in models/ and tests/v13/, and the chain and flat-channel
generators of tools/figure_runs.py (findings F1 and F3).
"""
import json, os, re, subprocess, sys, tempfile, time, glob, hashlib
sys.path.insert(0, os.path.dirname(__file__))
import outread
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
B = os.path.abspath(sys.argv[1]); KW = os.path.join(B, 'kwswmm-musl'); ST = os.path.join(B, 'stockseq-musl')
M = os.path.join(R, 'models'); V = os.path.join(R, 'tests', 'v13'); TD = tempfile.mkdtemp()
EX = ['flatPass', 'flatGrade', 'flatVol', 'hglSteps', 'hglMax', 'strictN', 'strictMax', 'dummyNodes', 'gateFallback', 'inletLimited']
BASE = ['split', 'back', 'allocs', 'maxImb', 'loopSteps', 'meanSweeps', 'maxSweeps', 'nonConv', 'maxRes', 'headIt']
N = [0]

def run(txt_or_path, split=None, loop=None, rev=None, feat=None, flat=None, exe=KW, tag='m'):
    """Run one engine; returns rc, continuity (flow, quality), errors, warnings, stats, the .out and the run time."""
    N[0] += 1
    if os.path.exists(str(txt_or_path)): txt = open(txt_or_path, encoding='latin-1').read()
    else: txt = txt_or_path
    inp, rpt, out = (os.path.join(TD, tag + e) for e in ('.inp', '.rpt', '.out'))
    open(inp, 'w', encoding='latin-1').write(txt)
    for f in (rpt, out):
        if os.path.exists(f): os.remove(f)
    env = {}
    if split is not None: env['KWSPLIT'] = str(split)
    if loop is not None: env['KWLOOP'] = str(loop)
    if rev is not None: env['KWREVERSE'] = str(rev)
    if feat is not None: env['KWFEATURES'] = str(feat)
    if flat is not None: env['KWFLAT'] = flat
    if exe == KW: env['KWSTATSEX'] = '1'
    t0 = time.perf_counter(); p = subprocess.run([exe, inp, rpt, out], env=env, capture_output=True, text=True, timeout=900); dt = time.perf_counter() - t0
    r = open(rpt, encoding='latin-1').read() if os.path.exists(rpt) else ''
    def cont(name):
        m = re.search(name + r' Continuity.*?Continuity Error \(%\) \.+\s+(\S+)', r, re.S)
        return float(m.group(1)) if m else None
    st = {}
    m = re.search(r'rc=(-?\d+) ' + ' '.join(k + r'=(\S+)' for k in BASE), p.stdout)
    if m: st.update(rc=int(m.group(1)), **{k: float(v) for k, v in zip(BASE, m.groups()[1:])})
    m = re.search(r'ex ' + ' '.join(k + r'=(\S+)' for k in EX), p.stdout)
    if m: st.update({k: float(v) for k, v in zip(EX, m.groups())})
    errs = sorted(set(int(x) for x in re.findall(r'(?m)^\s*ERROR (\d+)', r)))
    o = outread.read(out) if (os.path.exists(out) and not errs and os.path.getsize(out) > 100) else None
    return dict(rc=st.get('rc'), cont=cont('Flow Routing'), qual=cont('Quality Routing'), errs=errs,
                warn=re.findall(r'(?m)^\s*(WARNING \d+[^\n]*)', r)[:6], st=st, out=o, rpt=r, ms=dt * 1000,
                outbytes=open(out, 'rb').read() if os.path.exists(out) else b'')

def peak(o, link): return max(o['link'](o['links'].index(link), 0))
def series(o, link): return o['link'](o['links'].index(link), 0)
def share_at_peak(o, links):
    S = [series(o, L) for L in links]; tot = [sum(max(0, s[k]) for s in S) for k in range(len(S[0]))]
    k = max(range(len(tot)), key=lambda i: tot[i])
    return [round(max(0, s[k]) / tot[k], 4) if tot[k] > 0 else 0 for s in S], round(tot[k], 3)
def first_flow(o, link, tol=0.01):
    s = series(o, link)
    for k, v in enumerate(s):
        if v > tol: return round((k + 1) * o['step'] / 60.0, 1)   # minutes from the start
    return None
def cutOf(rpt):
    L = rpt.splitlines(); i = next((i for i, l in enumerate(L) if l.startswith('Loop-closing links')), None)
    return L[i + 1].strip() if i is not None and i + 1 < len(L) else None
def set_routing(txt, m): return re.sub(r'(?m)^FLOW_ROUTING\s+\S+', 'FLOW_ROUTING         ' + m, txt)
res = {}; md = []

# ---------------------------------------------------------------- INLET and ENVELOPE on two splits
res['inlet_envelope'] = []
for net, outs in (('models/split.inp', ['CA', 'CB']), ('tests/v13/inlet_steep.inp', ['CA', 'CB'])):
    txt = open(os.path.join(R, net)).read()
    dw = run(set_routing(txt, 'DYNWAVE'), exe=ST); sh, tot = share_at_peak(dw['out'], outs)
    rows = [dict(case='stock 5.2.4, dynamic wave', share=sh, total=tot, peaks=[round(peak(dw['out'], L), 3) for L in outs], cont=dw['cont'])]
    if 'inlet_steep' in net:
        cul = set_routing(txt, 'DYNWAVE').replace('CB CIRCULAR 1.5 0 0 0 1', 'CB CIRCULAR 1.5 0 0 0 1 1')
        assert cul.count('0 0 0 1 1') == 1
        dc = run(cul, exe=ST); sh, tot = share_at_peak(dc['out'], outs)
        rows.append(dict(case='stock 5.2.4, dynamic wave, CB given culvert code 1 (inlet control)', share=sh, total=tot,
                         peaks=[round(peak(dc['out'], L), 3) for L in outs], cont=dc['cont'], errs=dc['errs']))
    for lab, f in (('HEAD', 0), ('HEAD + INLET', 1), ('HEAD + ENVELOPE', 2), ('HEAD + INLET + ENVELOPE', 3)):
        k = run(txt, 1, 1, feat=f); sh, tot = share_at_peak(k['out'], outs)
        rows.append(dict(case=lab, share=sh, total=tot, peaks=[round(peak(k['out'], L), 3) for L in outs], cont=k['cont'],
                         inletLimited=k['st'].get('inletLimited'), maxImb=k['st'].get('maxImb'), headIt=k['st'].get('headIt')))
    res['inlet_envelope'].append(dict(net=net, outlets=outs, rows=rows))

# ---------------------------------------------------------------- AREA_GATE
txt = open(os.path.join(V, 'area_gate.inp')).read()
rows = []
dw = run(set_routing(txt, 'DYNWAVE'), exe=ST)
rows.append(dict(case='stock 5.2.4, dynamic wave', cb_starts_min=first_flow(dw['out'], 'CB'), share=share_at_peak(dw['out'], ['CA', 'CB'])[0], cont=dw['cont'],
                 cb_vol=round(sum(series(dw['out'], 'CB')) * dw['out']['step'], 0)))
for lab, s, f in (('HEAD', 1, 0), ('CAPACITY', 2, 0), ('AREA', 3, 0), ('AREA + AREA_GATE', 3, 4)):
    k = run(txt, s, 1, feat=f)
    rows.append(dict(case=lab, cb_starts_min=first_flow(k['out'], 'CB'), share=share_at_peak(k['out'], ['CA', 'CB'])[0], cont=k['cont'],
                     cb_vol=round(sum(series(k['out'], 'CB')) * k['out']['step'], 0), gateFallback=k['st'].get('gateFallback'), maxImb=k['st'].get('maxImb')))
res['area_gate'] = rows

# ---------------------------------------------------------------- DUMMY
txt = open(os.path.join(V, 'dummy_split.inp')).read()
rows = []
for lab, s, f, exe in (('stock 5.2.4 KW', None, None, ST), ('v1.3 HEAD, DUMMY off', 1, 0, KW), ('v1.3 HEAD + DUMMY', 1, 8, KW), ('v1.3 CAPACITY + DUMMY', 2, 8, KW)):
    k = run(txt, s, 1 if s else None, feat=f, exe=exe)
    row = dict(case=lab, errs=k['errs'], cont=k['cont'])
    if k['out']:
        row.update(peaks=dict(CA=round(peak(k['out'], 'CA'), 3), D1=round(peak(k['out'], 'D1'), 3)),
                   d1_starts_min=first_flow(k['out'], 'D1'), maxImb=k['st'].get('maxImb'), dummyNodes=k['st'].get('dummyNodes'),
                   j2_max_depth=round(max(k['out']['node'](k['out']['nodes'].index('J2'), 0)), 3))
    rows.append(row)
dw = run(set_routing(txt, 'DYNWAVE'), exe=ST)
rows.append(dict(case='stock 5.2.4, dynamic wave', errs=dw['errs'], cont=dw['cont']))
res['dummy'] = rows

# ---------------------------------------------------------------- FLAT
res['flat'] = []
for net in ('adverse_outfall.inp', 'adverse_short.inp'):
    txt = open(os.path.join(V, net)).read(); rows = []
    for lab, rev, f in (('stock 5.2.4 KW', None, None), ('reverse off', 0, 0), ('reverse on', 1, 0), ('FLAT, reverse off', 0, 16), ('FLAT, reverse on', 1, 16)):
        k = run(txt, 1 if rev is not None else None, 1 if rev is not None else None, rev, f, exe=ST if rev is None else KW)
        row = dict(case=lab, errs=k['errs'], cont=k['cont'], flatPass=k['st'].get('flatPass'), flatGrade=k['st'].get('flatGrade'))
        if k['out']: row['outfall_peak'] = round(max(k['out']['node'](k['out']['nodes'].index('O1'), 4)), 3)
        rows.append(row)
    fixed = re.sub(r'(?m)^O1 98\.4 ', 'O1 97.6 ', txt) if 'outfall' in net else re.sub(r'(?m)^J3 99\.2 ', 'J3 98.98 ', txt)
    k = run(fixed, exe=ST)
    rows.append(dict(case='stock 5.2.4 KW, the conduit regraded by hand to run downhill', errs=k['errs'], cont=k['cont'],
                     outfall_peak=round(max(k['out']['node'](k['out']['nodes'].index('O1'), 4)), 3) if k['out'] else None))
    res['flat'].append(dict(net='tests/v13/' + net, rows=rows))

# ---------------------------------------------------------------- STRICT_KW and ENVELOPE on the chain (F1)
ch = open(os.path.join(M, 'chain30.inp')).read()
res['chain'] = []
q = 20.0
while q <= 46.0001:
    txt = re.sub(r'(?m)^Q1 (0:30|3:00) 30$', lambda m: 'Q1 %s %g' % (m.group(1), q), ch)
    row = dict(q=q)
    for lab, f in (('stock', None), ('off', 0), ('STRICT_KW', 256), ('ENVELOPE', 2), ('STRICT_KW+ENVELOPE', 258), ('KW_STORAGE', 512)):
        k = run(txt, None, None, feat=f, exe=ST if f is None else KW)
        row[lab] = k['cont']
        if f == 256: row['strictN'] = k['st'].get('strictN'); row['strictMaxStep_ft3'] = k['st'].get('strictMax')
        if k['out'] and f in (None, 256, 2): row['outPeak_' + lab] = round(max(k['out']['node'](k['out']['nodes'].index(k['out']['nodes'][-1]), 4)), 3)
    res['chain'].append(row); q += 0.5

# ---------------------------------------------------------------- KW_STORAGE and STRICT_KW on the flat channel (F3)
FLAT = open(os.path.join(R, 'tools', 'figure_runs.py')).read()
FLAT = FLAT[FLAT.index('FLAT = """') + 10:]; FLAT = FLAT[:FLAT.index('"""')]
res['flat_channel'] = []
for drop in (0.0, 0.1, 1.0):
    for qq in (0.03, 0.3, 3.0):
        txt = FLAT.format(zout=10 - drop, q=qq); row = dict(drop_ft=drop, q_cfs=qq)
        for lab, f in (('stock', None), ('STRICT_KW', 256), ('KW_STORAGE', 512), ('both', 768)):
            k = run(txt, None, None, feat=f, exe=ST if f is None else KW); row[lab] = k['cont']
            if f == 256: row['strictN'] = k['st'].get('strictN'); row['strictMaxStep_ft3'] = k['st'].get('strictMax')
        res['flat_channel'].append(row)

# ---------------------------------------------------------------- STRICT_KW and KW_STORAGE on every kinematic-wave test network
res['network_continuity'] = []
for f in sorted(glob.glob(os.path.join(M, '*.inp'))) + sorted(glob.glob(os.path.join(V, '*.inp'))):
    txt = open(f).read()
    if re.search(r'(?m)^FLOW_ROUTING\s+DYNWAVE', txt): continue
    row = dict(net=os.path.relpath(f, R))
    rv = 1 if 'adverse' in f else 0
    fl = 16 if 'adverse' in f else 0
    du = 8 if 'dummy' in f else 0
    o = run(txt, 1, 1, rv, fl | du)
    row['off'] = o['cont']
    s = run(txt, 1, 1, rv, fl | du | 256); row['STRICT_KW'] = s['cont']; row['strictN'] = s['st'].get('strictN'); row['strictMaxStep_ft3'] = s['st'].get('strictMax')
    w = run(txt, 1, 1, rv, fl | du | 512); row['KW_STORAGE'] = w['cont']; row['KW_STORAGE_out_identical'] = (w['outbytes'] == o['outbytes'])
    b2 = run(txt, 1, 1, rv, fl | du | 768); row['STRICT_KW+KW_STORAGE'] = b2['cont']
    res['network_continuity'].append(row)

# ---------------------------------------------------------------- one long pipe filling (F3's mechanism at length)
res['long_pipe'] = []
for L in (1000, 20000):
    for dur in ('02:00:00', '06:00:00', '23:59:00'):
        txt = FLAT.format(zout=10 - 0.0002 * L, q=5.0).replace('C A O 1000', 'C A O %d' % L)
        txt = txt.replace('END_DATE 01/02/2026\nEND_TIME 00:00:00', 'END_DATE 01/01/2026\nEND_TIME %s' % dur).replace('TRAPEZOIDAL 5 2 1 1 1', 'CIRCULAR 3.5 0 0 0 1')
        txt += '\n[REPORT]\nNODES ALL\nLINKS ALL\n'
        assert 'CIRCULAR 3.5' in txt and dur in txt
        row = dict(length_ft=L, hours=dur)
        for lab, f, exe, rt in (('stock KW', None, ST, None), ('STRICT_KW', 256, KW, None), ('KW_STORAGE', 512, KW, None),
                                ('STRICT_KW+KW_STORAGE', 768, KW, None), ('stock DW', None, ST, 'DYNWAVE')):
            k = run(set_routing(txt, rt) if rt else txt, None, None, feat=f, exe=exe); row[lab] = k['cont']
            if k['out']:
                q = k['out']['node'](k['out']['nodes'].index('O'), 4)
                row['arrival_min_' + lab] = next((round((i + 1) * k['out']['step'] / 60.0, 1) for i, v in enumerate(q) if v > 2.5), None)
        res['long_pipe'].append(row)

# ---------------------------------------------------------------- loops: LOOP_SCOPE, WEIGHTED_CUTS, AITKEN, HGL_CHECK
loops = [os.path.join(M, n) for n in ('loop.inp', 'loopactive.inp')] + [os.path.join(V, n) for n in ('loop_quality.inp', 'loopactive_renamed.inp', 'loop_tree.inp')]
u5 = os.path.join(TD, 'user5_kw.inp'); open(u5, 'w').write(set_routing(open(os.path.join(R, 'tests', 'owa_user', 'user5.inp'), encoding='latin-1').read(), 'KINWAVE'))
loops.append(u5)
res['loops'] = []
for f in loops:
    txt = open(f, encoding='latin-1').read(); row = dict(net=os.path.relpath(f, R) if f != u5 else 'tests/owa_user/user5.inp switched to KINWAVE, reversal on')
    rv = 1 if f == u5 else 0
    base = run(txt, 1, 1, rv, feat=0)
    if not base['st'].get('back'):
        row['back'] = 0; res['loops'].append(row); continue
    row['back'] = base['st']['back']
    row['default'] = dict(cont=base['cont'], qual=base['qual'], meanSweeps=base['st']['meanSweeps'], maxSweeps=base['st']['maxSweeps'], nonConv=base['st']['nonConv'])
    sc = run(txt, 1, 1, rv, feat=32)
    row['loop_scope_identical'] = (sc['outbytes'] == base['outbytes'])
    # timing: 7 alternating runs each, medians
    ta, tb = [], []
    for _ in range(7):
        ta.append(run(txt, 1, 1, rv, feat=0)['ms']); tb.append(run(txt, 1, 1, rv, feat=32)['ms'])
    row['ms_default'] = round(sorted(ta)[3], 1); row['ms_scope'] = round(sorted(tb)[3], 1)
    for lab, fb in (('WEIGHTED_CUTS', 64), ('AITKEN', 128), ('WEIGHTED_CUTS+AITKEN', 192)):
        k = run(txt, 1, 1, rv, feat=fb)
        pk = max(abs(peak(k['out'], L) - peak(base['out'], L)) for L in base['out']['links'])
        row[lab] = dict(cont=k['cont'], meanSweeps=k['st']['meanSweeps'], maxSweeps=k['st']['maxSweeps'], nonConv=k['st']['nonConv'],
                        maxRes=k['st']['maxRes'], largest_peak_change_cfs=round(pk, 4), identical=(k['outbytes'] == base['outbytes']),
                        cut=cutOf(k['rpt']))
    row['default']['cut'] = cutOf(base['rpt'])
    h = run(txt, 1, 1, rv, feat=1024)
    lines = h['rpt'].splitlines(); i0 = next((i for i, l in enumerate(lines) if 'Adverse head around loops' in l), None)
    row['HGL_CHECK'] = dict(identical=(h['outbytes'] == base['outbytes']), hglSteps=h['st'].get('hglSteps'), hglMax=h['st'].get('hglMax'),
                            lines=[l.strip() for l in lines[i0:i0 + 6] if l.strip()] if i0 is not None else [])
    if 'renamed' in f:
        orig = run(open(os.path.join(M, 'loopactive.inp')).read(), 1, 1, feat=0)
        def maxdiff(a, b):
            return round(max(abs(x - y) for L in a['links'] for x, y in zip(a['link'](a['links'].index(L), 0), b['link'](b['links'].index(L), 0))), 5)
        wc = run(txt, 1, 1, feat=64)
        row['vs_original'] = dict(default_max_flow_diff_cfs=maxdiff(base['out'], orig['out']), weighted_cuts_max_flow_diff_cfs=maxdiff(wc['out'], orig['out']))
    res['loops'].append(row)

# ---------------------------------------------------------------- the pragma
pr = os.path.join(V, 'split_pragma.inp'); plain = os.path.join(M, 'split.inp')
a = run(pr); b = run(plain, 1, 1); c = run(pr, 0, 0); d = run(pr, exe=ST); e = run(plain, exe=ST)
dwp = run(set_routing(open(pr).read(), 'DYNWAVE'), exe=ST); dwn = run(set_routing(open(plain).read(), 'DYNWAVE'), exe=ST)
bad = run(os.path.join(V, 'split_pragma_bad.inp'))
strip = lambda r: [l for l in r.splitlines() if not re.search(r'Analysis begun|Analysis ended|Total elapsed|KW/SF extension|KW_OPTIONS|split.inp with a|split KINWAVE', l)]
res['pragma'] = dict(
    pragma_alone_runs=(a['errs'] == [] and a['outbytes'] == b['outbytes']),
    pragma_report_line=[l.strip() for l in a['rpt'].splitlines() if 'KW_OPTIONS' in l or 'pragma' in l.lower()][:3],
    caller_off_wins=c['errs'],
    stock_ignores_kw=(d['errs'] == e['errs'] and d['outbytes'] == e['outbytes'] and strip(d['rpt']) == strip(e['rpt'])), stock_errs=d['errs'],
    stock_ignores_dw=(dwp['outbytes'] == dwn['outbytes']),
    bad_word_errs=bad['errs'], bad_word_lines=[l.strip() for l in bad['rpt'].splitlines() if 'BOGUS' in l or 'KW_OPTIONS' in l][:3], bad_runs=bool(bad['out']))

# ---------------------------------------------------------------- quality around a loop
lq = os.path.join(V, 'loop_quality.inp')
res['loop_quality'] = {}
for lab, f in (('default', 0), ('LOOP_SCOPE', 32), ('AITKEN', 128)):
    k = run(lq, 1, 1, feat=f); res['loop_quality'][lab] = dict(flow=k['cont'], quality=k['qual'])
dwq = run(set_routing(open(lq).read(), 'DYNWAVE'), exe=ST); res['loop_quality']['stock dynamic wave'] = dict(flow=dwq['cont'], quality=dwq['qual'])

res['engine_runs'] = N[0]
for k, v in res.items():
    if isinstance(v, list):
        for r in v:
            if isinstance(r, dict): r.pop('out', None)
json.dump(res, open(os.path.join(R, 'results', 'v13_features.json'), 'w'), indent=1, default=str)
print(json.dumps(res, indent=1, default=str)[:20000])
