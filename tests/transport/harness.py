"""swmm5-transport test harness.

Each case is one network written twice: as a SWMM 4.4H Transport deck (.dat)
and as a SWMM5 .inp, from the same numbers. The SWMM4 Transport block is the
reference; SWMM5 is run under TRANSPORT, KINWAVE (stock rules) and DYNWAVE.

  python3 harness.py <swmm44h.exe> <trswmm> <workdir> [case ...]

Writes <workdir>/<case>/ with both inputs, the outputs, and results.json.
"""
import json, math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools'))
import outread  # noqa: E402

DT = 60.0          # routing step, s
HOURS = 8.0

# --- a network: nodes (manholes) and conduits (each to one downstream node);
#     the last node is the outlet. Shapes: CIRCULAR (g1 = diameter),
#     RECT_CLOSED (g1 = height, g2 = width), TRAPEZOIDAL (g1 depth, g2 bottom,
#     side slopes 1:z both sides as g3, run/rise).
def chain(n, length, slope, shape, g1, g2=0.0, rough=0.013, g3=0.0):
    nodes = [str(i + 1) for i in range(n + 1)]
    conds = [dict(id=str(101 + i), up=nodes[i], dn=nodes[i + 1], L=length, S=slope,
                  shape=shape, g1=g1, g2=g2, g3=g3, n=rough) for i in range(n)]
    return nodes, conds

def tri(t0, tp, t1, qp, base=0.0):
    return [(0.0, base), (t0, base), (tp, qp), (t1, base), (HOURS + 1.0, base)]

CASES = {}
def case(name, nodes, conds, inflows, note, dividers=None):
    CASES[name] = dict(nodes=nodes, conds=conds, inflows=inflows, note=note, dividers=dividers or {})

n_, c_ = chain(3, 500.0, 0.005, 'CIRCULAR', 2.0)
case('c1_chain_partfull', n_, c_, {'1': tri(0.5, 1.5, 3.5, 10.0)},
     '3 x 500 ft 2 ft pipes at 0.5%, peak 10 cfs (Qfull 16.0)')
case('c2_chain_envelope', n_, c_, {'1': tri(0.5, 1.5, 3.5, 17.0)},
     'same, peak 17 cfs: between full flow (16.0) and maximum flow (17.3)')
case('c3_chain_surcharge', n_, c_, {'1': tri(0.5, 1.5, 3.5, 25.0)},
     'same, peak 25 cfs: surcharge storage at the first manhole')
n_, c_ = chain(3, 3000.0, 0.002, 'CIRCULAR', 3.0)
case('c4_long_mild', n_, c_, {'1': tri(0.5, 1.0, 2.5, 20.0)},
     '3 x 3000 ft 3 ft pipes at 0.2%, sharp peak 20 cfs (Qfull 30.0)')
# --- a tree: two branches meet at manhole 3, trunk to 5
nodes = ['1', '2', '3', '4', '5', '11', '12']
conds = [dict(id='101', up='1', dn='2', L=600.0, S=0.004, shape='CIRCULAR', g1=2.0, g2=0, g3=0, n=0.013),
         dict(id='102', up='2', dn='3', L=600.0, S=0.004, shape='CIRCULAR', g1=2.0, g2=0, g3=0, n=0.013),
         dict(id='111', up='11', dn='12', L=800.0, S=0.006, shape='CIRCULAR', g1=1.5, g2=0, g3=0, n=0.013),
         dict(id='112', up='12', dn='3', L=800.0, S=0.006, shape='CIRCULAR', g1=1.5, g2=0, g3=0, n=0.013),
         dict(id='103', up='3', dn='4', L=1000.0, S=0.003, shape='CIRCULAR', g1=2.5, g2=0, g3=0, n=0.013),
         dict(id='104', up='4', dn='5', L=1000.0, S=0.003, shape='CIRCULAR', g1=2.5, g2=0, g3=0, n=0.013)]
case('c5_tree_confluence', nodes, conds, {'1': tri(0.5, 1.5, 3.0, 12.0), '11': tri(0.75, 1.25, 2.5, 9.0)},
     'two branches (2 ft, 1.5 ft) into a 2.5 ft trunk (Qfull 22.1) that surcharges at the confluence')
n_, c_ = chain(3, 800.0, 0.003, 'RECT_CLOSED', 3.0, 4.0, 0.015)
case('c6_box_chain', n_, c_, {'1': tri(0.5, 1.5, 4.0, 60.0)},
     '3 x 800 ft 3 ft x 4 ft boxes at 0.3%, peak 60 cfs')
n_, c_ = chain(3, 400.0, 0.05, 'CIRCULAR', 1.5)
case('c7_steep_supercritical', n_, c_, {'1': tri(0.5, 1.0, 2.0, 15.0)},
     '3 x 400 ft 1.5 ft pipes at 5%: Transport flags them supercritical, no iteration')
n_, c_ = chain(4, 1500.0, 0.0008, 'CIRCULAR', 4.0)
case('c8_flat_long', n_, c_, {'1': tri(0.5, 2.0, 5.0, 30.0)},
     '4 x 1500 ft 4 ft pipes at 0.08%, peak 30 cfs (Qfull 39.0)')

# --- a cutoff divider: manhole 2 splits; 6 cfs stays in the 1.5 ft pipe
#     102 (undiverted), the rest goes to the 2 ft relief 202
nodes = ['1', '2', '3', '4', '13', '14']
conds = [dict(id='101', up='1', dn='2', L=500.0, S=0.005, shape='CIRCULAR', g1=2.5, g2=0, g3=0, n=0.013),
         dict(id='102', up='2', dn='3', L=700.0, S=0.004, shape='CIRCULAR', g1=1.5, g2=0, g3=0, n=0.013),
         dict(id='103', up='3', dn='4', L=700.0, S=0.004, shape='CIRCULAR', g1=1.5, g2=0, g3=0, n=0.013),
         dict(id='202', up='2', dn='13', L=600.0, S=0.006, shape='CIRCULAR', g1=2.0, g2=0, g3=0, n=0.013),
         dict(id='203', up='13', dn='14', L=600.0, S=0.006, shape='CIRCULAR', g1=2.0, g2=0, g3=0, n=0.013)]
case('c9_cutoff_divider', nodes, conds, {'1': tri(0.5, 1.5, 3.5, 25.0)},
     'Transport type 21 divider = SWMM5 CUTOFF divider at 6 cfs; two outfalls', dividers={'2': (6.0, '102', '202')})
n_, c_ = chain(3, 600.0, 0.004, 'CIRCULAR', 2.0)
for c in c_: c['barrels'] = 2
case('c10_twin_barrels', n_, c_, {'1': tri(0.5, 1.5, 3.5, 30.0)},
     '3 x 600 ft twin 2 ft barrels at 0.4%, peak 30 cfs (2 x 14.3 full)')
n_, c_ = chain(3, 2000.0, 0.001, 'TRAPEZOIDAL', 4.0, 6.0, 0.035, 2.0)
case('c11_trapezoid_channel', n_, c_, {'1': tri(0.5, 2.0, 5.0, 150.0)},
     '3 x 2000 ft trapezoidal channels (6 ft base, 2H:1V, 4 ft deep, n 0.035) at 0.1%, peak 150 cfs')

# ---------------------------------------------------------------------------
def series(points):
    return points

def interp(points, t):
    for (t0, q0), (t1, q1) in zip(points, points[1:]):
        if t0 <= t <= t1:
            return q0 if t1 == t0 else q0 + (q1 - q0) * (t - t0) / (t1 - t0)
    return points[-1][1]

def elevations(nodes, conds):
    """Invert elevations from the outlet up, 100 ft at the outlet."""
    dn_of = {}
    for c in conds:
        dn_of.setdefault(c['up'], c)
    z = {}
    def get(n):
        if n in z: return z[n]
        c = dn_of.get(n)
        z[n] = 100.0 if c is None else get(c['dn']) + c['L'] * c['S']
        return z[n]
    for n in nodes: get(n)
    return z

def write_swmm4(cs, path):
    nodes, conds, inflows = cs['nodes'], cs['conds'], cs['inflows']
    ups = {n: [c['id'] for c in conds if c['dn'] == n] for n in nodes}
    order = []                      # elements upstream first (Transport sorts anyway)
    for n in nodes:
        order.append(('N', n))
    ty = {'CIRCULAR': 1, 'RECT_CLOSED': 2, 'TRAPEZOIDAL': 13}
    inp = list(inflows)
    times = sorted({t for pts in inflows.values() for t, _ in pts})
    outlets = [n for n in nodes if n not in {c['up'] for c in conds}]
    printed = [c['id'] for c in conds][:7 - len(outlets)] + outlets
    L = []
    L += ["SW    1      0       9", "MM   7       1         2          3        10         11        12       13",
          "$TRANSPORT", "A1  '%s'" % cs['name'], "A1  'swmm5-transport harness'",
          "B0   1     1      1      0",
          "B1  %d    %d     0     %d     0    1      0     4   20260101  0      1" % (int(HOURS * 3600 / DT), len(inp), len(printed)),
          "B2  %.1f  0.0001  0.0    0.0  0.00001   0.0" % DT,
          "B3   1      0       0       0", "C1   0      0"]
    divs = cs.get('dividers', {})
    for n in nodes:
        u = (ups[n] + ['0', '0', '0'])[:3]
        if n in divs:
            cut, und, _ = divs[n]
            L.append("E1 %6s %6s %6s %6s 21   0.0 %6.2f   0     0     0     0 %6s" % (n, u[0], u[1], u[2], cut, und))
        else:
            L.append("E1 %6s %6s %6s %6s 19   0.0  0   0     0     0     0       0" % (n, u[0], u[1], u[2]))
    for c in conds:
        L.append("E1 %6s %6s      0      0 %2d %8.1f %6.2f %8.5f %6.4f %6.2f %d %6.2f" % (
            c['id'], c['up'], ty[c['shape']], c['L'], c['g1'], c['S'], c['n'], c['g2'], c.get('barrels', 1), c['g3']))
    L.append("I1  " + "  ".join(inp))
    L.append("J2  " + "  ".join(printed))
    for t in times:
        L.append("R1 %8.4f " % t + " ".join("%10.4f" % interp(inflows[n], t) for n in inp))
    L.append("$ENDPROGRAM")
    open(path, 'w').write("\n".join(L) + "\n")
    return printed

def write_swmm5(cs, path, routing):
    nodes, conds, inflows = cs['nodes'], cs['conds'], cs['inflows']
    z = elevations(nodes, conds)
    outs = [n for n in nodes if n not in {c['up'] for c in conds}]
    divs = cs.get('dividers', {})
    L = ["[TITLE]", cs['name'], "", "[OPTIONS]", "FLOW_UNITS CFS", "INFILTRATION HORTON",
         "FLOW_ROUTING %s" % routing, "LINK_OFFSETS DEPTH", "START_DATE 01/01/2026", "START_TIME 00:00:00",
         "REPORT_START_DATE 01/01/2026", "REPORT_START_TIME 00:00:00", "END_DATE 01/01/2026",
         "END_TIME %02d:00:00" % int(HOURS), "REPORT_STEP 00:01:00", "WET_STEP 00:01:00", "DRY_STEP 00:01:00",
         "ROUTING_STEP %d" % int(DT), "ALLOW_PONDING NO", "INERTIAL_DAMPING PARTIAL",
         "VARIABLE_STEP 0.75" if routing == 'DYNWAVE' else "VARIABLE_STEP 0",
         "NORMAL_FLOW_LIMITED BOTH", "MIN_SURFAREA 12.566", "", "[JUNCTIONS]"]
    for n in nodes:
        if n not in outs and n not in divs:
            L.append("%s %.4f 15 0 0 0" % (n, z[n]))
    L += ["", "[OUTFALLS]"] + ["%s %.4f FREE NO" % (o, z[o]) for o in outs]
    if divs:
        L += ["", "[DIVIDERS]"] + ["%s %.4f %s CUTOFF %.4f 15 0 0 0" % (n, z[n], d[2], d[0]) for n, d in divs.items()]
    L += ["", "[CONDUITS]"]
    for c in conds:
        # keep every conduit at its own slope: a mismatch with the node
        # inverts becomes a drop at the outlet or a raised inlet
        gap = z[c['up']] - c['L'] * c['S'] - z[c['dn']]
        off1, off2 = (0.0, gap) if gap >= 0 else (-gap, 0.0)
        L.append("%s %s %s %.2f %.4f %.4f %.4f 0 0" % (c['id'], c['up'], c['dn'], c['L'], c['n'], off1, off2))
    L += ["", "[XSECTIONS]"]
    for c in conds:
        if c['shape'] == 'TRAPEZOIDAL':
            L.append("%s TRAPEZOIDAL %.3f %.3f %.3f %.3f %d" % (c['id'], c['g1'], c['g2'], c['g3'], c['g3'], c.get('barrels', 1)))
        else:
            L.append("%s %s %.3f %.3f 0 0 %d" % (c['id'], c['shape'], c['g1'], c['g2'], c.get('barrels', 1)))
    L += ["", "[INFLOWS]"]
    for n in inflows:
        L.append('%s FLOW TS_%s FLOW 1.0 1.0' % (n, n))
    L += ["", "[TIMESERIES]"]
    for n, pts in inflows.items():
        # SWMM5 takes an external inflow at the start of a routing step,
        # SWMM4 Transport at its end (TRANS.FOR advances TIME first): the
        # series is moved one step earlier so both route the same inflow
        for t, q in pts:
            t5 = t - DT / 3600.0
            if t5 < 0.0:
                if t > 0.0: L.append("TS_%s %.6f %.4f" % (n, 0.0, interp(pts, DT / 3600.0)))
                continue
            L.append("TS_%s %.6f %.4f" % (n, t5, q))
    L += ["", "[REPORT]", "INPUT NO", "CONTROLS NO", "NODES ALL", "LINKS ALL", ""]
    open(path, 'w').write("\n".join(L) + "\n")

def read_swmm4(txt, printed):
    """Routed hydrographs from the J2 print table: {element: [q at step 1..N]}."""
    lines = open(txt, encoding='latin-1').read().split('\n')
    res = {e: [] for e in printed}
    i = 0
    while i < len(lines):
        if 'MO/DA/YEAR HR:MIN:SEC' in lines[i] and 'STEP' in lines[i]:
            ids = lines[i].split('STEP')[1].split()
            i += 2
            while i < len(lines):
                p = lines[i].split()
                if len(p) < 6 or '/' not in p[0]:
                    break
                vals = p[-len(ids):]
                for e, v in zip(ids, vals):
                    if e in res:
                        res[e].append(float(v))
                i += 1
        i += 1
    cont = None
    for l in lines:
        if 'Percent flow continuity error' in l:
            cont = float(l.split('....')[-1].split('=')[0])
    sur = 0.0
    return res, cont

def read_rpt(rpt):
    t = open(rpt, encoding='latin-1').read()
    cont = None
    seen = 0
    for l in t.split('\n'):
        if 'Flow Routing Continuity' in l:
            seen = 1
        if seen and 'Continuity Error (%)' in l:
            cont = float(l.split()[-1]); break
    err = None
    for l in t.split('\n'):
        if 'ERROR' in l:
            err = l.strip(); break
    flood = None
    for l in t.split('\n'):
        if 'Flooding Loss' in l and seen:
            flood = float(l.split()[-2]) if len(l.split()) > 3 else None
    return cont, err

def metrics(ref, sim):
    n = min(len(ref), len(sim))
    ref, sim = ref[:n], sim[:n]
    if n == 0:
        return {}
    pr, ps = max(ref), max(sim)
    tr, ts = ref.index(pr), sim.index(ps)
    vr, vs = sum(ref) * DT, sum(sim) * DT
    mean = sum(ref) / n
    sse = sum((a - b) ** 2 for a, b in zip(ref, sim))
    sst = sum((a - mean) ** 2 for a in ref) or 1e-30
    return dict(peak_ref=round(pr, 4), peak=round(ps, 4), peak_diff_pct=round(100 * (ps - pr) / pr, 3) if pr else 0,
                tpeak_ref_min=tr + 1, tpeak_min=ts + 1, vol_diff_pct=round(100 * (vs - vr) / vr, 3) if vr else 0,
                nse=round(1 - sse / sst, 5), max_abs=round(max(abs(a - b) for a, b in zip(ref, sim)), 4))

def run_case(name, s4exe, s5exe, work, extra_env=None):
    cs = dict(CASES[name]); cs['name'] = name
    d = os.path.join(work, name); os.makedirs(d, exist_ok=True)
    printed = write_swmm4(cs, os.path.join(d, 's4.dat'))
    subprocess.run([s4exe, 's4.dat', 's4.out'], cwd=d, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    raw = open(os.path.join(d, 's4.out'), 'rb').read().replace(b'\x00', b'').replace(b'\x0c', b'')
    open(os.path.join(d, 's4.txt'), 'wb').write(raw)
    ref, c4 = read_swmm4(os.path.join(d, 's4.txt'), printed)
    out = dict(case=name, note=cs['note'], swmm4=dict(continuity_pct=c4), runs={})
    for routing in ('TRANSPORT', 'KINWAVE', 'DYNWAVE'):
        tag = routing.lower()
        inp = os.path.join(d, tag + '.inp')
        write_swmm5(cs, inp, routing)
        env = dict(os.environ); env.update(extra_env or {})
        p = subprocess.run([s5exe, inp, inp[:-4] + '.rpt', inp[:-4] + '.out'], cwd=d, env=env,
                           capture_output=True, text=True)
        cont, err = read_rpt(inp[:-4] + '.rpt')
        r = dict(continuity_pct=cont, error=err, stdout=p.stdout.strip().split('\n')[-1] if p.stdout else '')
        try:
            o = outread.read(inp[:-4] + '.out')
            r['links'] = {}
            for e in printed:
                if e in o['links']:
                    sim = o['link'](o['links'].index(e), 0)
                elif e in o['nodes']:
                    sim = o['node'](o['nodes'].index(e), 4)
                else:
                    continue
                r['links'][e] = metrics(ref[e], sim)
        except Exception as ex:  # noqa: BLE001
            r['read_error'] = str(ex)
        out['runs'][tag] = r
    json.dump(out, open(os.path.join(d, 'results.json'), 'w'), indent=1)
    return out

if __name__ == '__main__':
    s4, s5, work = sys.argv[1:4]
    names = sys.argv[4:] or list(CASES)
    allres = [run_case(n, os.path.abspath(s4), os.path.abspath(s5), os.path.abspath(work)) for n in names]
    json.dump(allres, open(os.path.join(work, 'all.json'), 'w'), indent=1)
    for r in allres:
        print('==', r['case'], '| SWMM4 continuity %s%%' % r['swmm4']['continuity_pct'])
        for tag, x in r['runs'].items():
            last = list(x.get('links', {}).items())[-1] if x.get('links') else None
            print('  %-9s cont %7s  %s' % (tag, x['continuity_pct'], x['error'] or ''))
            for e, m in x.get('links', {}).items():
                if 'peak' not in m: continue
                print('     %-5s peak %8.3f vs %8.3f (%+6.2f%%)  tpk %4d vs %4d  vol %+6.2f%%  NSE %.4f  max|d| %.3f' % (
                    e, m['peak'], m['peak_ref'], m['peak_diff_pct'], m['tpeak_min'], m['tpeak_ref_min'],
                    m['vol_diff_pct'], m['nse'], m['max_abs']))
