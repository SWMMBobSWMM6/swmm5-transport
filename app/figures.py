"""Doc figures as SVG, drawn from real numbers. python3 app/figures.py <harness work dir>
Writes app/doc/figs.json: {id: {"app": svg using the page's CSS variables, "print": svg with fixed
light colours for the .docx}, ...}. Flows are shown in m3/s (SI, Bob's standing choice)."""
import json, math, os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, 'tools'))
import outread  # noqa: E402
work = sys.argv[1]
D = json.load(open(os.path.join(R, 'app', 'data', 'app-data.json')))
CFS = 0.0283168
PAL = {  # var name -> print colour (the light theme's values)
    'ink': ('var(--f-ink)', '#1b2733'), 'dim': ('var(--f-dim)', '#5a6878'), 'line': ('var(--f-line)', '#cfd8e3'),
    'face': ('var(--f-face)', '#ffffff'), 'soft': ('var(--f-soft)', '#eef3f8'), 'a': ('var(--f-a)', '#1f6fd1'),
    'b': ('var(--f-b)', '#a15c00'), 'c': ('var(--f-c)', '#15803d'), 'd': ('var(--f-d)', '#b91c1c'),
    'e': ('var(--f-e)', '#7e22ce'), 'f': ('var(--f-f)', '#0f766e')}
def svg(body, w, h, mode):
    for k, (v, p) in PAL.items():
        body = body.replace('{' + k + '}', v if mode == 'app' else p)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="IBM Plex Sans, Helvetica, Arial, sans-serif" role="img">' + \
        (f'<rect width="{w}" height="{h}" fill="#ffffff"/>' if mode == 'print' else '') + body + '</svg>'
def t(x, y, s, size=12, fill='{ink}', anchor='start', weight=400):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>'
def nice(lo, hi, n=5):
    span = hi - lo or 1; st = 10 ** math.floor(math.log10(span / n)); e = span / n / st
    step = st * (10 if e >= 5 else 5 if e >= 2 else 2 if e >= 1 else 1)
    v = math.ceil(lo / step) * step; out = []
    while v <= hi + 1e-9 * span: out.append(round(v, 10)); v += step
    return out
def axes(W, H, L, Rm, T, B, x0, x1, y0, y1, xl, yl, logy=False):
    X = lambda x: L + (W - L - Rm) * (x - x0) / (x1 - x0)
    if logy:
        Y = lambda y: T + (H - T - B) * (1 - (math.log10(max(y, 10 ** y0)) - y0) / (y1 - y0))
    else:
        Y = lambda y: T + (H - T - B) * (1 - (y - y0) / (y1 - y0))
    g = f'<rect x="{L}" y="{T}" width="{W - L - Rm}" height="{H - T - B}" fill="{{face}}" stroke="{{line}}"/>'
    ys = [10 ** k for k in range(int(y0), int(y1) + 1)] if logy else nice(y0, y1)
    for yv in ys:
        g += f'<line x1="{L}" x2="{W - Rm}" y1="{Y(yv):.1f}" y2="{Y(yv):.1f}" stroke="{{line}}"/>' + t(L - 6, Y(yv) + 4, (f'{yv:g}' if not logy else f'{yv:g}'), 11, '{dim}', 'end')
    if xl:
        for xv in nice(x0, x1, 6):
            if x0 - 1e-9 <= xv <= x1 + 1e-9:
                g += f'<line x1="{X(xv):.1f}" x2="{X(xv):.1f}" y1="{H - B}" y2="{H - B + 4}" stroke="{{line}}"/>' + t(X(xv), H - B + 16, f'{xv:g}', 11, '{dim}', 'middle')
    return X, Y, g + t((L + W - Rm) / 2, H - B + 32, xl, 12, '{dim}', 'middle') + \
        f'<text x="14" y="{(T + H - B) / 2:.1f}" font-size="12" fill="{{dim}}" text-anchor="middle" transform="rotate(-90 14 {(T + H - B) / 2:.1f})">{yl}</text>'
def path(xs, ys, X, Y):
    return 'M' + 'L'.join(f'{X(a):.1f} {Y(b):.1f}' for a, b in zip(xs, ys))
def legend(items, x, y):
    g = ''
    for i, (lab, col, dash, wd) in enumerate(items):
        yy = y + 18 * i
        g += f'<line x1="{x}" x2="{x + 26}" y1="{yy}" y2="{yy}" stroke="{col}" stroke-width="{wd}" {"stroke-dasharray=" + chr(34) + dash + chr(34) if dash else ""}/>' + t(x + 32, yy + 4, lab, 11.5)
    return g
F = {}

# ---- F1 mechanism: one Transport conduit step
def f1():
    W, H = 760, 300; g = ''
    g += f'<rect x="40" y="70" width="90" height="170" rx="6" fill="{{soft}}" stroke="{{ink}}"/>' + t(85, 60, 'upstream junction', 12, '{ink}', 'middle', 600)
    g += f'<rect x="48" y="150" width="74" height="82" fill="{{b}}" opacity="0.35"/>' + t(85, 190, 'surcharge', 11, '{ink}', 'middle') + t(85, 204, 'storage', 11, '{ink}', 'middle')
    g += t(85, 222, '(unlimited)', 10, '{dim}', 'middle')
    g += f'<path d="M130 200 L620 245" stroke="{{ink}}" stroke-width="2" fill="none"/><path d="M130 160 L620 205" stroke="{{ink}}" stroke-width="2" fill="none"/>'
    g += f'<path d="M130 178 L620 230 L620 245 L130 200 Z" fill="{{a}}" opacity="0.45"/>'
    g += f'<rect x="620" y="150" width="90" height="120" rx="6" fill="{{soft}}" stroke="{{ink}}"/>' + t(665, 140, 'downstream', 12, '{ink}', 'middle', 600)
    g += t(140, 262, 'inlet: q1, A1 on the rising limb of Q(A)', 11.5, '{ink}') + t(612, 285, 'outlet: q2, A2 from continuity', 11.5, '{ink}', 'end')
    g += f'<path d="M140 120 L600 195" stroke="{{e}}" stroke-width="2" stroke-dasharray="7 5" fill="none"/>' + t(300, 118, 'total-head slope: WSLOPE = S0 + (y1 - y2)/L + (V1² - V2²)/(2gL)', 11.5, '{e}')
    g += f'<path d="M110 90 C 150 40, 210 40, 240 92" stroke="{{b}}" stroke-width="2" fill="none" marker-end="url(#ar)"/>' + t(250, 78, 'inflow above PSIMAX × Qf: pipe takes Qs, rest waits', 11.5, '{b}')
    g = '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="' + '{b}' + '"/></marker></defs>' + g
    g += t(380, 20, 'Up to four passes a step: a new Qf from WSLOPE, then continuity for A2, until Qf settles to 0.0001', 11, '{dim}', 'middle')
    return W, H, g
# ---- F2 data path
def f2():
    W, H = 760, 260; g = ''
    def box(x, y, w, h, s1, s2='', col='{soft}'):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{col}" stroke="{{line}}"/>' + t(x + w / 2, y + h / 2 - (4 if s2 else -4), s1, 12, '{ink}', 'middle', 600) + (t(x + w / 2, y + h / 2 + 13, s2, 10.5, '{dim}', 'middle') if s2 else '')
    def arr(x1, y1, x2, y2):
        return f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{{dim}}" stroke-width="1.6" marker-end="url(#a2)"/>'
    g += '<defs><marker id="a2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="' + '{dim}' + '"/></marker></defs>'
    g += box(20, 30, 150, 54, 'SWMM5 .inp', 'one network') + box(200, 30, 200, 54, 'FLOW_ROUTING line', 'DYNWAVE, KINWAVE or TRANSPORT')
    g += box(440, 10, 140, 40, 'dynwave.c', '') + box(440, 60, 140, 40, 'kinwave.c', '') + box(440, 110, 140, 40, 'tranrout.c', '', '{soft}')
    g += box(620, 50, 120, 54, '.out + .rpt', 'per engine')
    g += arr(170, 57, 198, 57) + arr(400, 50, 438, 30) + arr(400, 57, 438, 80) + arr(400, 64, 438, 130) + arr(580, 30, 618, 70) + arr(580, 80, 618, 77) + arr(580, 130, 618, 90)
    g += box(20, 180, 150, 54, 'SWMM4 deck', 'same numbers') + box(220, 180, 170, 54, 'SWMM 4.4H', 'gfortran build') + box(440, 180, 140, 54, 'printed output', 'hydrographs')
    g += box(620, 180, 120, 54, 'compare', 'NSE, peak, volume')
    g += arr(170, 207, 218, 207) + arr(390, 207, 438, 207) + arr(580, 207, 618, 207) + arr(680, 106, 680, 178)
    g += t(380, 168, 'harness.py writes both from one description; the SWMM5 inflow series starts one step earlier', 10.5, '{dim}', 'middle')
    return W, H, g
# ---- F3 math: Q-A curve and the continuity line, circular pipe
def psi_circ(a):
    if a <= 0: return 0.0
    lo, hi = 0.0, 2 * math.pi
    for _ in range(60):
        th = (lo + hi) / 2
        if (th - math.sin(th)) / (2 * math.pi) < a: lo = th
        else: hi = th
    th = (lo + hi) / 2
    return a * (1 - math.sin(th) / th) ** (2 / 3)
def f3():
    W, H, L, Rm, T, B = 760, 330, 64, 200, 16, 42
    X, Y, g = axes(W, H, L, Rm, T, B, 0.6, 1.0, 0.6, 1.12, 'A / A_full (normalized area)', 'Q / Q_f (normalized flow)')
    xs = [0.6 + 0.4 * i / 400 for i in range(401)]; ys = [psi_circ(x) for x in xs]
    g += f'<path d="{path(xs, ys, X, Y)}" stroke="{{a}}" stroke-width="2.4" fill="none"/>'
    pk = max(range(len(ys)), key=lambda i: ys[i]); amax, pmax = xs[pk], ys[pk]
    g += f'<circle cx="{X(amax):.1f}" cy="{Y(pmax):.1f}" r="4" fill="{{b}}"/>' + t(X(0.62), Y(1.09), f'orange dot: PSIMAX {pmax:.3f} at A/A_full {amax:.3f}', 11, '{b}')
    a1, a2 = 0.93, 1.0    # an illustrative line through two points of the curve (not from a run)
    C1 = -(psi_circ(a2) - psi_circ(a1)) / (a2 - a1); C2 = -psi_circ(a1) - C1 * a1
    lx = [0.84, 1]; ly = [-C2 - C1 * v for v in lx]
    g += f'<path d="{path(lx, ly, X, Y)}" stroke="{{e}}" stroke-width="2" stroke-dasharray="7 5" fill="none"/>'
    roots = []
    for i in range(400):
        f0 = ys[i] + C1 * xs[i] + C2; f1_ = ys[i + 1] + C1 * xs[i + 1] + C2
        if f0 * f1_ <= 0: roots.append(xs[i])
    for r in roots:
        g += f'<circle cx="{X(r):.1f}" cy="{Y(psi_circ(r)):.1f}" r="4.5" fill="none" stroke="{{d}}" stroke-width="2"/>'
    x0 = W - Rm + 14
    g += t(x0, 40, 'ψ(α) + C1 α + C2 = 0', 13, '{ink}', 'start', 600)
    g += t(x0, 62, 'ψ: the pipe\'s Q(A), blue', 11) + t(x0, 80, '−C1 α − C2: continuity, violet', 11) + t(x0, 98, 'a root: the outlet area', 11)
    g += t(x0, 126, 'C1 = A_f L / (Q_f Δt) · WT/WD', 11, '{dim}') + t(x0, 144, 'WT = WD = 0.6 (ROUTE.FOR,', 11, '{dim}') + t(x0, 160, 'and SWMM5 kinwave.c)', 11, '{dim}')
    g += t(x0, 188, 'Two roots: Transport takes', 11) + t(x0, 204, 'the first one met walking', 11) + t(x0, 220, 'from last step\'s area in the', 11) + t(x0, 236, 'direction the inlet moved.', 11)
    g += t(x0, 266, 'Curve: Manning in a circle,', 10.5, '{dim}') + t(x0, 281, 'computed. Line: illustrative.', 10.5, '{dim}')
    return W, H, g
# ---- F4 real result: c3 surcharge chain, conduit 101
def series(case, eng, el):
    o = outread.read(os.path.join(work, case, eng + '.out'))
    return list(o['link'](o['links'].index(el), 0)) if el in o['links'] else list(o['node'](o['nodes'].index(el), 4))
def f4(case='c3_chain_surcharge', el='101', t1=4.5):
    W, H, L, Rm, T, B = 760, 380, 64, 16, 16, 102
    c = next(c for c in D['cases'] if c['id'] == case)
    s4 = [v * CFS for v in c['s4'][el]]
    sr = {e: [v * CFS for v in series(case, e, el)] for e in ('transport', 'kinwave', 'dynwave')}
    n = int(t1 * 60); tt = [(i + 1) / 60 for i in range(n)]
    ymax = max(max(s4[:n]), *(max(v[:n]) for v in sr.values())) * 1.08
    X, Y, g = axes(W, H, L, Rm, T, B, 0, t1, 0, ymax, 'hours', 'flow in conduit 101 (m³/s)')
    inflow = [harness_tri(x) * CFS for x in tt]
    g += f'<path d="{path(tt, inflow, X, Y)}" stroke="{{dim}}" stroke-width="1.2" stroke-dasharray="2 3" fill="none"/>'
    g += f'<path d="{path(tt, sr["dynwave"][:n], X, Y)}" stroke="{{e}}" stroke-width="1.8" stroke-dasharray="7 5" fill="none"/>'
    g += f'<path d="{path(tt, sr["kinwave"][:n], X, Y)}" stroke="{{b}}" stroke-width="1.8" stroke-dasharray="2 4" fill="none"/>'
    g += f'<path d="{path(tt, s4[:n], X, Y)}" stroke="{{ink}}" stroke-width="5" opacity="0.28" fill="none"/>'
    g += f'<path d="{path(tt, sr["transport"][:n], X, Y)}" stroke="{{f}}" stroke-width="2" fill="none"/>'
    g += legend([('SWMM 4.4H Transport, printed (wide band)', '{ink}', '', 5), ('swmm5-transport TRANSPORT', '{f}', '', 2), ('inflow at manhole 1', '{dim}', '2 3', 1.2)], L + 10, H - 48)
    g += legend([('SWMM5 KINWAVE (stock rules)', '{b}', '2 4', 1.8), ('SWMM5 DYNWAVE', '{e}', '7 5', 1.8)], L + 370, H - 48)
    return W, H, g
def harness_tri(h):
    pts = [(0, 0), (0.5, 0), (1.5, 25.0), (3.5, 0), (9, 0)]
    for (a, qa), (b, qb) in zip(pts, pts[1:]):
        if a <= h <= b: return qa + (qb - qa) * (h - a) / (b - a)
    return 0
# ---- F5 comparison: worst peak error per case
def f5():
    W, H, L, Rm, T, B = 760, 340, 64, 16, 16, 96
    cs = D['cases']; n = len(cs)
    X, Y, g = axes(W, H, L, Rm, T, B, 0, n, -3, 2, '', 'worst peak difference from SWMM 4.4H (%, log)', logy=True)
    bw = (W - L - Rm) / n / 4.2
    for i, c in enumerate(cs):
        for k, (eng, col) in enumerate((('transport', '{f}'), ('kinwave', '{b}'), ('dynwave', '{e}'))):
            v = max(abs(m['peak_diff_pct']) for m in c['native'][eng].values() if 'peak' in m)
            x = L + (W - L - Rm) * i / n + bw * (0.6 + k * 1.05); y = Y(max(v, 0.001))
            g += f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{H - B - y:.1f}" fill="{col}"/>'
        g += f'<text x="{L + (W - L - Rm) * (i + 0.5) / n:.1f}" y="{H - B + 14}" font-size="10.5" fill="{{dim}}" text-anchor="end" transform="rotate(-35 {L + (W - L - Rm) * (i + 0.5) / n:.1f} {H - B + 14})">{c["id"].split("_", 1)[0]} {c["id"].split("_", 1)[1].replace("_", " ")}</text>'
    g += legend([('TRANSPORT', '{f}', '', 8), ('KINWAVE', '{b}', '', 8), ('DYNWAVE', '{e}', '', 8)], W - Rm - 130, T + 18)
    g += t(L + 6, T + 16, 'Bars at the floor are below 0.001%', 10.5, '{dim}')
    return W, H, g
# ---- F6 limits: the capacity rule
def f6():
    W, H, L, Rm, T, B = 760, 300, 64, 220, 16, 42
    pm = max(psi_circ(i / 2000) for i in range(2001))
    X, Y, g = axes(W, H, L, Rm, T, B, 0, 1.5, 0, 1.6, 'inflow offered / slope-based full flow Q_s', 'flow / Q_s')
    xs = [i / 300 * 1.5 for i in range(301)]
    taken = [x if x <= pm else 1.0 for x in xs]
    g += f'<path d="M{X(pm):.1f} {Y(1):.1f} ' + ' '.join(f'L{X(x):.1f} {Y(x):.1f}' for x in xs if x > pm) + f' L{X(1.5):.1f} {Y(1):.1f} Z" fill="{{b}}" opacity="0.3"/>'
    g += f'<path d="{path(xs, xs, X, Y)}" stroke="{{dim}}" stroke-width="1.2" stroke-dasharray="3 4" fill="none"/>'
    g += f'<path d="{path([x for x in xs if x <= pm], [x for x in xs if x <= pm], X, Y)}" stroke="{{f}}" stroke-width="2.6" fill="none"/>'
    g += f'<path d="M{X(pm):.1f} {Y(1):.1f} L{X(1.5):.1f} {Y(1):.1f}" stroke="{{f}}" stroke-width="2.6" fill="none"/>'
    g += f'<path d="M{X(pm):.1f} {Y(pm):.1f} L{X(pm):.1f} {Y(1):.1f}" stroke="{{d}}" stroke-width="1.5" stroke-dasharray="3 3"/>'
    x0 = W - Rm + 14
    g += t(x0, 40, 'What the pipe takes', 12.5, '{ink}', 'start', 600) + t(x0, 60, f'up to {pm:.3f} Q_s: all of it', 11) + t(x0, 78, f'above {pm:.3f} Q_s: exactly Q_s', 11)
    g += t(x0, 106, 'Orange: water held at the', 11) + t(x0, 122, 'upstream junction, offered', 11) + t(x0, 138, 'again next step (SURGE2)', 11)
    g += t(x0, 166, 'Not modelled at all:', 11.5, '{d}', 'start', 600) + t(x0, 184, 'backwater, reverse flow,', 11) + t(x0, 200, 'pressurized pipes', 11)
    g += t(x0, 230, 'Circular pipe, from the rule', 10.5, '{dim}') + t(x0, 245, 'in TRANS.FOR and tranrout.c', 10.5, '{dim}')
    return W, H, g
# ---- F7 corpus
def f7():
    W, H = 760, 320; c = D['corpus']; g = ''
    groups = [('Continuity within 1%', [c['dw_continuity'].get('<=1%', 0), c['kw_continuity'].get('<=1%', 0), c['tr_continuity'].get('<=1%', 0)]),
              ('Models with a flooding loss', [c['flooding_models']['dw_floods'], c['flooding_models']['kw_floods'], c['flooding_models']['tr_floods']]),
              ('Outfall volume within 5% of DYNWAVE', [None, c['kw_vs_dw_outfall_volume'].get('<=1%', 0) + c['kw_vs_dw_outfall_volume'].get('<=5%', 0), c['tr_vs_dw_outfall_volume'].get('<=1%', 0) + c['tr_vs_dw_outfall_volume'].get('<=5%', 0)]),
              ('Outfall peak within 5% of DYNWAVE', [None, c['kw_vs_dw_outfall_peak'].get('<=1%', 0) + c['kw_vs_dw_outfall_peak'].get('<=5%', 0), c['tr_vs_dw_outfall_peak'].get('<=1%', 0) + c['tr_vs_dw_outfall_peak'].get('<=5%', 0)])]
    cols = ['{e}', '{b}', '{f}']; names = ['DYNWAVE', 'KINWAVE', 'TRANSPORT']; L0 = 250; sc = (W - L0 - 70) / 1009
    y = 30
    for lab, vals in groups:
        g += t(L0 - 10, y + 22, lab, 12, '{ink}', 'end', 600)
        for k, v in enumerate(vals):
            yy = y + k * 15
            if v is None: continue
            g += f'<rect x="{L0}" y="{yy}" width="{v * sc:.1f}" height="12" fill="{cols[k]}"/>' + t(L0 + v * sc + 5, yy + 10.5, f'{v}', 10.5)
        y += 62
    for k, (n_, c_) in enumerate(zip(names, cols)):
        g += f'<rect x="{L0 + k * 130}" y="{y}" width="14" height="12" fill="{c_}"/>' + t(L0 + k * 130 + 20, y + 10.5, n_, 11.5)
    g += t(L0, y + 34, f'1,009 corpus models where all three engines finished with flow to an outfall (of {c["models"]:,} DYNWAVE models)', 10.5, '{dim}')
    return W, H, g
for fid, fn, cap in [
    ('fig-mechanism', f1, 'One Transport conduit step. The head slope sets the full flow, continuity sets the outlet, and inflow above the maximum waits at the junction.'),
    ('fig-datapath', f2, 'One description, two programs. Every network is written once for SWMM 4.4H and once for SWMM5, and the printed SWMM4 hydrographs are the reference.'),
    ('fig-math', f3, 'The equation each pass solves. A closed pipe\'s Q(A) rises to 1.076 times full flow and falls again, so the continuity line can cross it twice.'),
    ('fig-result', f4, 'Conduit 101 under a 0.708 m³/s inflow peak: TRANSPORT lies on SWMM 4.4H\'s printed hydrograph (NSE 1.0000). Stock KINWAVE loses the excess and DYNWAVE pushes it through under pressure.'),
    ('fig-compare', f5, 'Worst peak difference from SWMM 4.4H by case. TRANSPORT stays within 0.28%. KINWAVE reaches 10.95% and DYNWAVE 54.38%.'),
    ('fig-limits', f6, 'The capacity rule and the gap it leaves: a pipe takes up to 1.076 Qs, then exactly Qs. The orange wedge is stored, never lost.'),
    ('fig-corpus', f7, 'The 1729 corpus forced to TRANSPORT: best continuity of the three engines, far less flooding, nearer dynamic wave on volume but not on peaks.')]:
    W, H, body = fn()
    F[fid] = dict(caption=cap, app=svg(body, W, H, 'app'), print=svg(body, W, H, 'print'), w=W, h=H)
json.dump(F, open(os.path.join(R, 'app', 'doc', 'figs.json'), 'w'))
for k, v in F.items():
    open(f'/tmp/{k}.svg', 'w').write(v['print'])
print('figures', list(F))
