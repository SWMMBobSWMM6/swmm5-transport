#!/usr/bin/env python3
"""Gates for the v1.2 additions: junctions with weir, orifice or outlet links, and reversed
adverse conduits. Uses the networks in tests/regulators/.

  python3 tools/regulator_check.py <build-dir>

1. Refusals: stock 5.2.4 and swmm5-kw with the options off give the same ERROR 133/139/115;
   with them on the network runs.
2. The split, recomputed independently (STEADY routing, where every link's reported flow is its
   allocation): for each reporting period, the junction's total inflow from the .out file is split
   in Python by the same rule written from the equations (rectangular open channel at normal
   flow, transverse weir Q = Cw L h^1.5, functional outlet Q = a h^b), and compared with the
   engine's link flows.
3. Conservation (swmm_getKwStats v[3]) and routing continuity, KINWAVE and STEADY.
4. Order: links shuffled and the regulator sections moved ahead of [CONDUITS]: every link's peak
   and the continuity error unchanged.
5. Adverse conduits: adverse_backwards.inp (C2 drawn uphill) with reversal on against
   adverse_fixed.inp (C2 drawn downhill) in stock 5.2.4: every value in the .out the same,
   C2's flow with its sign flipped (the drawn direction, as dynamic wave reports it).
Prints one PASS/FAIL line per check and a summary line; exit 1 on any failure.
"""
import os, re, sys, subprocess, tempfile, random, math
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(R, 'tools'))
import outread
B = os.path.abspath(sys.argv[1]); TD = tempfile.mkdtemp(); NET = os.path.join(R, 'tests', 'regulators')
KW, STOCK = os.path.join(B, 'kwswmm'), os.path.join(B, 'stockseq')
fails = []; lines = []
def say(ok, msg):
    lines.append(('PASS ' if ok else 'FAIL ') + msg)
    if not ok: fails.append(msg)
def run(exe, inp, split=0, loop=0, rev=0, tag='a'):
    rpt, out = os.path.join(TD, tag + '.rpt'), os.path.join(TD, tag + '.out')
    for f in (rpt, out):
        if os.path.exists(f): os.remove(f)
    p = subprocess.run([exe, inp, rpt, out], env={'KWSPLIT': str(split), 'KWLOOP': str(loop), 'KWREVERSE': str(rev)},
                       capture_output=True, text=True, cwd=TD)
    t = open(rpt, encoding='latin-1').read() if os.path.exists(rpt) else ''
    m = re.search(r'maxImb=(\S+)', p.stdout)
    return dict(rpt=rpt, out=out, text=t, errors=sorted(set(int(x) for x in re.findall(r'ERROR (\d+)', t))),
                maxImb=float(m.group(1)) if m else None, cont=cont(t))
def cont(t):
    i = t.find('Flow Routing Continuity'); m = re.search(r'Continuity Error \(%\) \.+\s+(-?[\d.]+)', t[i:]) if i >= 0 else None
    return float(m.group(1)) if m else None
def sections(txt):
    sec = None; d = {}
    for l in txt.splitlines():
        s = l.split(';')[0].strip()
        if not s: continue
        if s.startswith('['): sec = s.upper(); d.setdefault(sec, []); continue
        d[sec].append(s.split())
    return d
def routed(inp, method):
    p = os.path.join(TD, 'm_' + os.path.basename(inp))
    open(p, 'w').write(re.sub(r'(?m)^FLOW_ROUTING\s+\S+', 'FLOW_ROUTING         ' + method, open(inp).read())); return p

# ---------- independent ratings, written from the equations (US units) ----------
PHI = 1.486
def model_outlets(inp):
    d = sections(open(inp).read()); inv = {r[0]: float(r[1]) for k in ('[JUNCTIONS]', '[OUTFALLS]') for r in d.get(k, [])}
    xs = {r[0]: r for r in d.get('[XSECTIONS]', [])}; outs = []
    for r in d.get('[CONDUITS]', []):
        if r[1] != 'J1': continue
        L, n = float(r[3]), float(r[4]); z1 = inv[r[1]] + float(r[5]); z2 = inv[r[2]] + float(r[6]); dz = z1 - z2
        S = dz / math.sqrt(L * L - dz * dz); h, w = float(xs[r[0]][2]), float(xs[r[0]][3]); assert xs[r[0]][1] == 'RECT_OPEN'
        beta = PHI * math.sqrt(S) / n; cap = beta * (w * h) * ((w * h) / (w + 2 * h)) ** (2 / 3)
        def q(y, off=float(r[5]), h=h, w=w, beta=beta, cap=cap):
            yc = y - off
            if yc <= 0: return 0.0
            if yc >= h: return cap
            a = w * yc; return min(beta * a * (a / (w + 2 * yc)) ** (2 / 3), cap)
        outs.append((r[0], q))
    for r in d.get('[WEIRS]', []):
        if r[1] != 'J1': continue
        assert r[3] == 'TRANSVERSE' and r[7] == '0'
        crest, cw, length = float(r[4]), float(r[5]), float(xs[r[0]][3])
        outs.append((r[0], lambda y, c=crest, cw=cw, Lw=length: cw * Lw * (y - c) ** 1.5 if y > c else 0.0))
    for r in d.get('[OUTLETS]', []):
        if r[1] != 'J1': continue
        assert r[4] == 'FUNCTIONAL/DEPTH'
        off, a, b = float(r[3]), float(r[5]), float(r[6])
        outs.append((r[0], lambda y, off=off, a=a, b=b: a * (y - off) ** b if y > off else 0.0))
    return outs
def split(outs, Q):
    lo, hi = 0.0, 50.0
    for _ in range(200):
        y = 0.5 * (lo + hi)
        if sum(f(y) for _, f in outs) >= Q: hi = y
        else: lo = y
    return {k: f(hi) for k, f in outs}

nets = sorted(f for f in os.listdir(NET) if f.endswith('.inp') and not f.startswith('adverse'))
analytic = ('weir_overflow.inp', 'weir_side.inp', 'outlet_rating.inp', 'weir_only.inp', 'weirs_compound.inp')
nper = 0; worst = 0.0
for f in nets:
    inp = os.path.join(NET, f)
    for meth in ('STEADY', 'KINWAVE'):
        m = routed(inp, meth)
        st, off, on = run(STOCK, m, tag='s'), run(KW, m, tag='o'), run(KW, m, 1, 1, tag='n')
        say(st['errors'] and st['errors'] == off['errors'] and not on['errors'],
            f'{f} {meth}: stock ERROR {st["errors"]}, options off {off["errors"]}, on runs ({on["errors"] or "no error"})')
        say(on['maxImb'] is not None and on['maxImb'] <= 1e-9 and on['cont'] is not None and abs(on['cont']) <= 0.01,
            f'{f} {meth}: largest allocation gap {on["maxImb"]:.1e} cfs, routing continuity {on["cont"]}%')
        for mode in (2, 3):     # CAPACITY and AREA: a regulator junction uses the common level in every mode
            o2 = run(KW, m, mode, 1, tag='c')
            say(open(o2['out'], 'rb').read() == open(on['out'], 'rb').read(), f'{f} {meth}: split mode {mode} gives the same .out as HEAD')
        if meth == 'STEADY' and f in analytic:
            o = outread.read(on['out']); outs = model_outlets(inp); qin = o['node'](o['nodes'].index('J1'), 4)
            fl = {k: o['link'](o['links'].index(k), 0) for k, _ in outs}; bad = 0
            if f == 'weir_overflow.inp':   # the Doc essay's figure: engine against the independent split
                FIG = dict(network=f, qin=[round(x, 5) for x in qin], engine={k: [round(x, 5) for x in v] for k, v in fl.items()},
                           python={k: [round(split(outs, q)[k], 5) for q in [i * 0.25 for i in range(0, 181)]] for k, _ in outs},
                           python_q=[i * 0.25 for i in range(0, 181)])
            for k in range(o['periods']):
                exp = split(outs, qin[k]); nper += 1
                for name in fl:
                    e = abs(fl[name][k] - exp[name]); worst = max(worst, e)
                    if e > 2e-5 * max(qin[k], 1.0) + 1e-5: bad += 1
            say(bad == 0, f'{f}: {o["periods"]} periods split independently in Python, {bad} mismatches')
        # order: shuffle every link section, put the regulator sections first
        txt = open(m).read(); secs = re.split(r'(?m)^(?=\[)', txt); hdr, body = [], {}
        for s in secs:
            name = s.split('\n', 1)[0].strip().upper()
            body[name] = s
        regs = [k for k in ('[WEIRS]', '[ORIFICES]', '[OUTLETS]') if k in body]
        same = True
        def peaks(r):
            o = outread.read(r['out']); return {lk: round(max(o['link'](i, 0)), 4) for i, lk in enumerate(o['links'])}, r['cont']
        ref = peaks(on)
        for seed in (1, 2, 3):
            rnd = random.Random(seed); parts = []
            for s in secs:
                name = s.split('\n', 1)[0].strip().upper()
                if name in regs: continue
                if name == '[CONDUITS]':
                    for k in regs:
                        b = body[k].split('\n'); hd = [x for x in b[1:] if x.startswith(';;')]; rows = [x for x in b[1:] if x.strip() and not x.startswith(';;')]
                        rnd.shuffle(rows); parts.append('\n'.join([b[0]] + hd + rows) + '\n\n')
                if name in ('[CONDUITS]', '[JUNCTIONS]'):
                    b = s.split('\n'); hd = [x for x in b[1:] if x.startswith(';;')]; rows = [x for x in b[1:] if x.strip() and not x.startswith(';;')]
                    rnd.shuffle(rows); parts.append('\n'.join([b[0]] + hd + rows) + '\n\n')
                else: parts.append(s)
            p2 = os.path.join(TD, 'shuf.inp'); open(p2, 'w').write(''.join(parts))
            same = same and peaks(run(KW, p2, 1, 1, tag='p')) == ref
        say(same, f'{f} {meth}: three shuffles with the regulators listed first, link peaks and continuity unchanged')

# ---------- adverse conduits ----------
bk, fx = os.path.join(NET, 'adverse_backwards.inp'), os.path.join(NET, 'adverse_fixed.inp')
for meth in ('KINWAVE', 'STEADY'):
    mb, mf = routed(bk, meth), routed(fx, meth)
    st, off, on, rv = run(STOCK, mb, tag='s'), run(KW, mb, tag='o'), run(KW, mb, 1, 1, tag='n'), run(KW, mb, 0, 0, 1, tag='r')
    say(115 in st['errors'] and st['errors'] == off['errors'] and on['errors'] == [115] and not rv['errors'],
        f'adverse_backwards.inp {meth}: stock {st["errors"]}, options off {off["errors"]}, split and loops on {on["errors"]}, reversal on runs ({rv["errors"] or "no error"})')
    say('Adverse conduits reversed ... 1' in rv['text'] and '  C2' in rv['text'].split('Adverse conduits reversed')[1][:200],
        f'adverse_backwards.inp {meth}: report lists C2 as reversed')
    ref = run(STOCK, mf, tag='f'); a, b = outread.read(rv['out']), outread.read(ref['out']); bad = 0; neg = 0
    for i, lk in enumerate(a['links']):
        for v in range(5):
            x, y = a['link'](i, v), b['link'](i, v)
            if lk == 'C2' and v in (0, 2): neg += sum(1 for p, q in zip(x, y) if q > 0 and p == -q); y = [-q for q in y]
            bad += sum(1 for p, q in zip(x, y) if p != q)
    for i in range(len(a['nodes'])):
        for v in range(6): bad += sum(1 for p, q in zip(a['node'](i, v), b['node'](i, v)) if p != q)
    say(bad == 0 and neg > 0, f'adverse_backwards.inp {meth} reversed against adverse_fixed.inp in stock 5.2.4: {bad} values differ; C2 flow negative (drawn direction) in {neg} periods')
dw = run(STOCK, routed(bk, 'DYNWAVE'), tag='d'); o = outread.read(dw['out']); c2 = o['link'](o['links'].index('C2'), 0)
say(min(c2) < 0 and max(c2) <= 1e-6, f'adverse_backwards.inp DYNWAVE in stock 5.2.4 reports C2 negative too (min {min(c2):.3f} cfs): same sign convention')

import json
if 'FIG' in globals(): json.dump(FIG, open(os.path.join(R, 'results', 'regulator_fig.json'), 'w'))
print('\n'.join(lines))
print(f'regulator gate: {len(lines)} checks, {len(fails)} failures; {nper} periods split independently, largest difference {worst:.2e} cfs')
sys.exit(1 if fails else 0)
