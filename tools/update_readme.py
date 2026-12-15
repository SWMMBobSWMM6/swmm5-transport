#!/usr/bin/env python3
"""Rewrite the README's results block from results/gates.json and results/summary.json.

  python3 tools/update_readme.py
"""
import json, os
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
G = json.load(open(os.path.join(R, 'results', 'gates.json')))
sp = os.path.join(R, 'results', 'summary.json'); S = json.load(open(sp)) if os.path.exists(sp) else {}
F = json.load(open(os.path.join(R, 'results', 'figdata.json')))
L = ['<!-- RESULTS -->', f'Written by `tools/update_readme.py` from `results/`; the app\'s Verify tab and the Doc essay read the same files.', '',
     f'**Shipped test networks** (`python3 tools/gates.py build/kw`, {G["date"]}):', '', '| Gate | Result | |', '|---|---|---|']
cell = lambda s: str(s).replace('|', '\\|')
for g in G['gates']: L.append(f'| {cell(g[0])} | {cell(g[1])} | {"pass" if g[2] else "**FAIL**"} |')
NSET = sum(1 for l in open(os.path.join(R, 'results', 'corpus_set.txt')) if l.strip())
if S.get('passes'):
    T = S['total']
    v1sum = os.path.join(R, 'results', 'v1', 'summary.json')
    if os.path.exists(v1sum) and open(v1sum, 'rb').read() == open(os.path.join(R, 'results', 'summary.json'), 'rb').read():
        L += ['', '*The corpus tables below were run on engine v1 (29 to 31 October 2026). The reruns on v1.1 are in progress and will replace them; v1 and v1.1 write identical bytes on the 13 test networks.*']
    L += ['', f'**Corpus** ([SWMMBobSWMM6/1729-SWMM5-Models-2030](https://github.com/SWMMBobSWMM6/1729-SWMM5-Models-2030) at 9ee63bd, the {NSET:,}-model set swmm5-rust was gated on; `tools/corpus_gate.py`, {T["runs"]:,} engine runs):', '',
          '| Pass | Modes run through swmm5-kw | Models | Identical to stock | Refused by stock, run by swmm5-kw | Stock crashes, same crash | Different | Inconclusive |', '|---|---|---|---|---|---|---|---|']
    for p in S['passes']:
        L.append(f"| {p['label']} | {', '.join(p['modes'])} | {p['models']:,} | {p['identical']:,} | {p['census_ran']} | {p['crash_same']} | {p['different']} | {p['inconclusive']} |")
    L.append(f"| **All** | | **{T['models']:,}** | **{T['identical']:,}** | **{T['census_ran']}** | **{T['crash_same']}** | **{T['different']}** | **{T['inconclusive']}** |")
    L += ['', '"Identical" means the `.out` file byte for byte and the `.rpt` byte for byte after removing the three wall-clock lines, in every mode listed. Modes: 00 extension off, 11 HEAD + loops, 21 CAPACITY + loops, 31 AREA + loops. "Stock crashes": OpenSWMM 2026 code-review decks on which EPA 5.2.4 itself dies with a signal; swmm5-kw dies at the same point with the same partial output.']
    if S['census']: L.append('Refused by stock and run by swmm5-kw: ' + '; '.join(f"`{c['inp']}` (stock ERROR {', '.join(map(str, c['stock_errors']))}; swmm5-kw routing continuity {c['continuity']}% with HEAD)" for c in S['census']) + '.')
    if len(S['passes']) < 3:
        L.append(f"*Still running: {', '.join(n for n in ('the DYNWAVE pass', 'the interface-file pass') if not any((n.split()[1] in p['label']) or (n == 'the interface-file pass' and 'interface' in p['label']) for p in S['passes']))}. This table is updated when they finish.*")
    if S['inconclusive']: L.append('Inconclusive: ' + '; '.join(f"`{i['inp']}` ({i['why']})" for i in S['inconclusive']) + '.')
Wf = S.get('whatif')
if Wf:
    codes = ', '.join(f"ERROR {k} ×{v}" for k, v in sorted(Wf['census_error_codes'].items(), key=lambda kv: -kv[1]))
    V2 = Wf.get('v12') or {}
    L += ['', f"**What-if: every DYNWAVE corpus model switched to KINWAVE** (`tools/corpus_gate.py --force-routing KINWAVE --modes {','.join(Wf.get('modes', ['11']))}{',111' if V2 else ''}`, interface-file models left out; rules {', '.join({'11': 'HEAD', '21': 'CAPACITY', '31': 'AREA'}[m] for m in Wf.get('modes', ['11']))}, loops iterated{'; mode 111 is HEAD with adverse conduits reversed' if V2 else ''}). Not how these models were built; it measures how often a real network has a fork, a loop, a regulator leaving a manhole or a conduit drawn uphill." + (f" The {V2['rerun']:,} models stock refuses were rerun on engine v1.2 (4 December 2026); the {Wf['stock_ran']:,} it runs cannot reach the v1.2 code." if V2 else ''), '',
          '| | Models |', '|---|---|',
          f"| Switched to KINWAVE | {Wf['models']:,} |",
          f"| Stock runs it | {Wf['stock_ran']:,} (swmm5-kw identical in {Wf['identical']:,}, different in {Wf['different']}) |",
          f"| Stock stops on another input check (not a fork, loop, regulator or adverse slope) | {Wf['stock_other_errors']:,} (swmm5-kw gives the same report) |"]
    if V2:
        rb = V2['refused_by']
        L += [f"| Stock refuses with ERROR 133, 131, 139 or 115 | {Wf['census']:,} (133 in {rb['133']:,}, 131 in {rb['131']:,}, 139 in {rb['139']:,}, 115 in {rb['115']:,}; a model can have several) |",
              f"| ... and swmm5-kw runs it to the end, adverse conduits refused | {Wf['census_ran']:,} (per network, a median of {Wf['split_median']:g} split junction{'' if Wf['split_median'] == 1 else 's'} and {Wf['loop_median']:g} loop-closing link{'' if Wf['loop_median'] == 1 else 's'}, at most {Wf['split_max']:g} and {Wf['loop_max']:g}; routing continuity error beyond ±1% in {Wf['cont_over_1']}) |",
              f"| ... and swmm5-kw runs it to the end with adverse conduits reversed | {V2['ran_reverse']:,} |",
              f"| ... and swmm5-kw still stops, reversal on | {Wf['census'] - V2['ran_reverse']:,} (" + ', '.join(f"{'time cap' if k == 'timeout' else 'ERROR ' + k} ×{v}" for k, v in sorted(V2['reverse_stops'].items(), key=lambda kv: -kv[1])) + ") |"]
    else:
        L += [f"| Stock refuses with ERROR 133 or 131 | {Wf['census']:,} |",
              f"| ... and swmm5-kw runs it to the end | {Wf['census_ran']:,} |",
              f"| ... and swmm5-kw then stops on another check | {Wf['census_error']:,}" + (f" ({codes})" if codes else '') + ' |']
    L.append(f"| Inconclusive or stock crashes | {Wf['inconclusive'] + Wf['crash_same']} |")
    if V2: L += ['', 'Still refused with reversal on: ERROR 141 (an outfall with more than one connection), ERROR 133 where a fork has a pump among its outlets, ERROR 139 where a regulator leaves a divider or a junction that also has a pump, ERROR 107, and one run at the 120 s cap. The v1.1 networks among the rerun models (those v1.1 already routed) give the same continuity and run statistics in all three rules under v1.2.']
OL = os.path.join(R, 'results', 'whatif_outliers.json'); VCp = os.path.join(R, 'results', 'version_check.json')
if Wf and os.path.exists(OL):
    import collections
    O = json.load(open(OL)); cc = collections.Counter(o['cause'] for o in O)
    L += ['', f"In the v1.1 pass (the 234 networks it routed), the {len(O)} largest continuity errors among the switched models, traced with `tools/conduit_balance.sh` (`results/whatif_outliers.json`): "
          f"{cc.get('F1 at capacity', 0)} make water in conduits pinned at capacity (finding 1), {cc.get('F3 flat conduits', 0)} in flat conduits that never fill (finding 3), "
          f"{cc.get('model (stock DW also fails)', 0)} {'fails' if cc.get('model (stock DW also fails)', 0) == 1 else 'fail'} under stock DYNWAVE as well, {cc.get('not attributed (no conduit imbalance found)', 0) + cc.get('not attributed', 0)} not attributed. Three were made into trees and run through stock 5.2.4 (`results/tree_tests.md`)."]
if os.path.exists(VCp):
    V = json.load(open(VCp))['summary']; gap_old = max(V[k]['max_gap_old'] for k in ('HEAD', 'CAPACITY', 'AREA')); gap_new = max(V[k]['max_gap_new'] for k in ('HEAD', 'CAPACITY', 'AREA'))
    L += ['', f"Engine v1 against v1.1 on the {V['networks']:,} switched networks swmm5-kw routes (`tools/version_check.py`, `results/version_check.json`): output changed under HEAD in {V['HEAD']['changed']} "
          f"({V['HEAD']['changed_and_old_gap_closed']} of them where v1's allocation gap closed), under CAPACITY in {V['CAPACITY']['changed']} and under AREA in {V['AREA']['changed']}. "
          f"The largest allocation gap in any rule went from {gap_old:.2e} cfs (v1) to {gap_new:.1e} cfs (v1.1); "
          f"in the networks whose output changed it is now at most {max((x['m1']['imb_new'] or 0) for x in json.load(open(VCp))['rows'] if not x['m1']['out_same']):.1e} cfs, and every network whose output did not change has the same gap in both versions. See [Defects fixed in v1.1](#defects-fixed-in-v11)."]
OW = os.path.join(R, 'results', 'owa_user.json')
if os.path.exists(OW):
    J = json.load(open(OW)); nets = J['networks']
    def cell(e):
        if e.get('errors'): return 'ERROR ' + ', '.join(map(str, e['errors']))
        return f"{e['outflow']:,.1f} ac-ft ({e['vs_dw']['outflow_pct']:+.1f}%), peak {e['peak']:,.0f} cfs ({e['vs_dw']['peak_pct']:+.1f}%), continuity {e['cont']:+.2f}%"
    L += ['', f"**OWA's user1 to user5 against stock 5.2.4** (`tools/owa_user_check.py`, `results/owa_user.json`, networks in `tests/owa_user/`): {len(J['checks'])} checks, {len(J['failures'])} failures. "
          "Under their own DYNWAVE routing swmm5-kw gives stock's `.out` and `.rpt` in five option settings; switched to KINWAVE or STEADY with the options off it is stock byte for byte, refusals included; where stock routes the switched network, swmm5-kw with split and loops on gives the same `.out`. "
          "Below, each KINWAVE run against stock 5.2.4 dynamic wave on the original file (outflow at the outfalls, peak of the summed outfall inflow; user1 and user3 are CMS files, converted):", '',
          '| Network | Stock 5.2.4 DYNWAVE | Stock 5.2.4 KINWAVE | swmm5-kw KINWAVE, HEAD + loops | swmm5-kw KINWAVE, HEAD + loops + reversal |', '|---|---|---|---|---|']
    for n, rec in nets.items():
        d = rec['DYNWAVE_stock']
        L.append(f"| `{n}` | {d['outflow']:,.1f} ac-ft, peak {d['peak']:,.0f} cfs | {cell(rec['KINWAVE | stock 5.2.4'])} | {cell(rec['KINWAVE | HEAD + loops'])} | {cell(rec['KINWAVE | HEAD + loops + reversal'])} |")
    L += ['', 'Kinematic wave has no backwater, surcharge or ponding storage, so it passes more of user5\'s storm out by the end of the run and sheds the peaks dynamic wave attenuates; user2\'s loss is stock 5.2.4 at its small storage units (finding 4); user1 and user3 are stock kinematic wave throughout. STEADY and the CAPACITY and AREA rules are in the JSON.']
sh = {r['name']: r for r in F['split_shares']}
L += ['', '**Split against dynamic wave** (`split.inp`, 20 cfs into a 3.0 ft and a 1.5 ft outlet, at the moment the total outflow peaks; `tools/figure_runs.py`):', '',
      '| Routing and rule | 3.0 ft pipe | 1.5 ft pipe | Routing continuity |', '|---|---|---|---|']
for n in ('DYNWAVE (stock)', 'KINWAVE, HEAD', 'STEADY, HEAD', 'KINWAVE, CAPACITY', 'KINWAVE, AREA'):
    r = sh[n]; L.append(f"| {n} | {r['total'] * r['share'][0]:.2f} cfs ({100 * r['share'][0]:.1f}%) | {r['total'] * r['share'][1]:.2f} cfs ({100 * r['share'][1]:.1f}%) | {r['cont']:.3f}% |")
L.append('<!-- /RESULTS -->')
p = os.path.join(R, 'README.md'); t = open(p).read()
a = t.index('<!-- RESULTS -->'); b = t.index('<!-- /RESULTS -->') + len('<!-- /RESULTS -->')
open(p, 'w').write(t[:a] + '\n'.join(L) + t[b:])
print('README results block updated')
