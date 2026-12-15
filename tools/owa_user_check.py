#!/usr/bin/env python3
"""swmm5-kw against stock EPA SWMM 5.2.4 on the OWA example networks user1 to user5
(tests/owa_user/, copied from SWMMBobSWMM6/1729-SWMM5-Models-2030 OWA_USER at 9ee63bd).

  python3 tools/owa_user_check.py <build-dir>      writes results/owa_user.json

For each network:
 1. Its own routing (DYNWAVE): stock 5.2.4 against swmm5-kw in every option setting. The .out
    file must be byte-identical and the .rpt identical apart from its clock lines (dynamic wave
    never reaches the extension).
 2. Switched to KINWAVE and to STEADY: stock 5.2.4, then swmm5-kw with the options off (must be
    stock byte for byte, refusals included), with split HEAD and loops on, and with adverse
    conduits reversed as well (HEAD, CAPACITY, AREA).
 3. Every run that finishes is compared with stock 5.2.4 dynamic wave on the original file:
    volume leaving at the outfalls, flooding, the peak of the summed outfall inflow, and routing
    continuity. All volumes in acre-feet and flows in cfs (user1 and user3 are CMS files and are
    converted).
Exit 1 if a check in 1 or 2 fails; the comparisons in 3 are measurements, not pass/fail.
"""
import os, re, sys, json, subprocess, tempfile, hashlib
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(R, 'tools')); import outread
B = os.path.abspath(sys.argv[1]); KW, STOCK = os.path.join(B, 'kwswmm'), os.path.join(B, 'stockseq')
NET = os.path.join(R, 'tests', 'owa_user'); TD = tempfile.mkdtemp()
CLOCK = re.compile(rb'(?m)^\s*(Analysis begun on|Analysis ended on|Total elapsed time).*$')
fails = []; log = []
def check(ok, msg):
    log.append(('PASS ' if ok else 'FAIL ') + msg); print(log[-1], flush=True)
    if not ok: fails.append(msg)

def run(exe, inp, s=0, l=0, v=0, tag='a'):
    rpt, out = os.path.join(TD, tag + '.rpt'), os.path.join(TD, tag + '.out')
    for f in (rpt, out):
        if os.path.exists(f): os.remove(f)
    p = subprocess.run([exe, inp, rpt, out], env={'KWSPLIT': str(s), 'KWLOOP': str(l), 'KWREVERSE': str(v)},
                       capture_output=True, text=True, cwd=os.path.dirname(inp), timeout=1800)
    rb = open(rpt, 'rb').read() if os.path.exists(rpt) else b''
    ob = open(out, 'rb').read() if os.path.exists(out) else b''
    return dict(rpt=rpt, out=out, rb=rb, ob=ob, rc=p.returncode, stdout=p.stdout,
                errors=sorted(set(int(x) for x in re.findall(rb'ERROR (\d+)', rb))))

def metrics(r, inp):
    t = r['rb'].decode('latin-1'); cms = bool(re.search(r'(?m)^FLOW_UNITS\s+CMS', open(inp).read()))
    vol = 8.10713 if cms else 1.0          # hectare-metres -> acre-feet
    qf = 35.3147 if cms else 1.0            # m3/s -> cfs
    i = t.find('Flow Routing Continuity'); seg = t[i:i + 2000]
    g = lambda k: float(re.search(k + r' \.+\s+(-?[\d.]+)', seg).group(1))
    o = outread.read(r['out']); outf = [k for k, n in enumerate(o['nodes']) if n in outfalls(inp)]
    tot = [0.0] * o['periods']
    for k in outf:
        for p, q in enumerate(o['node'](k, 4)): tot[p] += q * qf
    m = dict(cont=g('Continuity Error \\(%\\)'), outflow=g('External Outflow') * vol, flooding=g('Flooding Loss') * vol,
             inflow=(g('Wet Weather Inflow') + g('Dry Weather Inflow') + g('Groundwater Inflow') + g('RDII Inflow') + g('External Inflow')) * vol,
             peak=max(tot) if tot else 0.0, step=o['step'])
    kb = t.find('KW/SF extension')
    if kb >= 0:
        blk = t[kb:kb + 4000]
        for key, lab in (('multi', 'Multi-outlet junctions'), ('regjunctions', 'Junctions with weir, orifice or outlet links'),
                         ('loops', 'Loop-closing links'), ('reversed', 'Adverse conduits reversed')):
            mm = re.search(re.escape(lab) + r' \.+ (\d+)', blk); m[key] = int(mm.group(1)) if mm else 0
        mm = re.search(r'Loop iteration: (\d+) steps, mean ([\d.]+) sweeps, max (\d+), (\d+) steps at the', t)
        if mm: m['loop_steps'], m['mean_sweeps'], m['steps_at_cap'] = int(mm.group(1)), float(mm.group(2)), int(mm.group(4))
    m['hydrograph'] = [round(x, 4) for x in tot]
    return m

def outfalls(inp):
    sec = None; ids = set()
    for line in open(inp, encoding='latin-1'):
        s = line.split(';')[0].strip()
        if s.startswith('['): sec = s.upper(); continue
        if sec == '[OUTFALLS]' and s: ids.add(s.split()[0])
    return ids

def routed(inp, method):
    p = os.path.join(os.path.dirname(inp), '.owa_' + method + '_' + os.path.basename(inp))
    open(p, 'w', encoding='latin-1').write(re.sub(r'(?m)^FLOW_ROUTING\s+\S+', 'FLOW_ROUTING         ' + method,
                                                    open(inp, encoding='latin-1').read())); return p

res = {}
for n in range(1, 6):
    name = f'user{n}.inp'; inp = os.path.join(NET, name); rec = res[name] = dict(sha=hashlib.sha256(open(inp, 'rb').read()).hexdigest()[:16])
    # 1. own routing (dynamic wave)
    st = run(STOCK, inp, tag='dw'); dw = metrics(st, inp); rec['DYNWAVE_stock'] = dw
    same = True
    for s, l, v in ((0, 0, 0), (1, 1, 0), (2, 1, 0), (3, 1, 0), (1, 1, 1)):
        k = run(KW, inp, s, l, v, tag='k')
        same = same and k['ob'] == st['ob'] and CLOCK.sub(b'', k['rb']) == CLOCK.sub(b'', st['rb'])
    check(same, f'{name} DYNWAVE: swmm5-kw in five option settings gives stock 5.2.4\'s .out and .rpt')
    # 2. switched to KINWAVE and STEADY
    for meth in ('KINWAVE', 'STEADY'):
        m = routed(inp, meth)
        try:
            st = run(STOCK, m, tag='s'); off = run(KW, m, tag='o')
            check(off['ob'] == st['ob'] and CLOCK.sub(b'', off['rb']) == CLOCK.sub(b'', st['rb']),
                  f'{name} {meth}: options off give stock 5.2.4 byte for byte (stock: {"ERROR " + str(st["errors"]) if st["errors"] else "runs"})')
            runs = {'stock 5.2.4': (st, None)}
            for lab, s, l, v in (('HEAD + loops', 1, 1, 0), ('HEAD + loops + reversal', 1, 1, 1),
                                 ('CAPACITY + loops + reversal', 2, 1, 1), ('AREA + loops + reversal', 3, 1, 1)):
                runs[lab] = (run(KW, m, s, l, v, tag='x' + str(s) + str(v)), None)
            for lab, (r, _) in runs.items():
                e = dict(rc=r['rc'], errors=r['errors'])
                if not r['errors'] and r['ob']:
                    mm = metrics(r, inp); e.update(mm)
                    e['vs_dw'] = dict(outflow_pct=100 * (mm['outflow'] - dw['outflow']) / dw['outflow'] if dw['outflow'] else None,
                                      peak_pct=100 * (mm['peak'] - dw['peak']) / dw['peak'] if dw['peak'] else None)
                rec[meth + ' | ' + lab] = e
            if not st['errors']:      # stock runs it: the extension must not change it
                h = runs['HEAD + loops'][0]
                check(h['ob'] == st['ob'], f'{name} {meth}: stock runs it, and swmm5-kw with split and loops on gives the same .out')
        finally:
            os.remove(m)
json.dump(dict(networks=res, checks=log, failures=fails), open(os.path.join(R, 'results', 'owa_user.json'), 'w'), indent=1)
print(f'OWA user gate: {len(log)} checks, {len(fails)} failures')
sys.exit(1 if fails else 0)
