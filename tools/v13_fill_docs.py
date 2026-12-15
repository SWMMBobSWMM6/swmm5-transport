#!/usr/bin/env python3
"""Write the corpus what-if numbers for v1.3 (results/v13_whatif.json) into README.md,
docs/VERIFICATION.md and app/swmm5-kw.md, between their markers.   python3 tools/v13_fill_docs.py"""
import json, os, re
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
W = json.load(open(os.path.join(R, 'results', 'v13_whatif.json')))
a = W['141']['m111f16']; b = W['115']['m11f16']; c = W['115']['m111f16']; S = W.get('strict')
n141, n115 = W['141']['models'], W['115']['models']
def rc(d, k): return d['rc'].get(k, 0)
short = (f"Of the {n141:,} models v1.2's reversal sent to ERROR 141, FLAT runs {rc(a, '0'):,} to the end; of the {n115:,} that stop on an adverse conduit "
         f"(ERROR 115), FLAT runs {rc(b, '0'):,} with reversal off and {rc(c, '0'):,} with it on. With reversal off, {b['within_1pct']:,} keep routing continuity "
         f"within 1%, {b['from_1_to_5']:,} between 1% and 5%, {b['beyond_5']:,} beyond.")
if S: short += f" Rerun with STRICT_KW and KW_STORAGE as well, {S['within_1pct']:,} of the {S['compared']:,} beyond 1% come within it ({S['beyond_5']:,} stay beyond 5%)."
long = (short + f" What still stops: ERROR 141 in {rc(a, '141')} of the first group (outfalls with an outlet link as drawn, which stock refuses too) and "
        f"ERROR 133 in {rc(a, '133')}; in the second, ERROR 133 in {rc(b, '133')} and {rc(c, '133')} (forks with a pump among the outlets; one, "
        f"`Hydraulics/EXAM2_WITH_DUMMY_LINK_SW5.inp`, a DUMMY link, which the DUMMY option runs) and ERROR 141 in {rc(b, '141')} and {rc(c, '141')} (stock refuses every one of these with ERROR 141 too); "
        f"{rc(a, 'timeout') + rc(b, 'timeout')} runs hit the 120 s cap. Records: `results/gate_whatif_v13_141.jsonl`, `_115.jsonl`"
        + (", `_strict.jsonl`" if S else '') + "; summary `results/v13_whatif.json` (`tools/v13_whatif_summary.py`).")
def put(path, tag, text):
    p = os.path.join(R, path); t = open(p).read()
    pat = re.compile(r'<!-- ' + tag + r' -->.*?(<!-- /' + tag + r' -->|$)', re.S | re.M)
    new = f'<!-- {tag} -->{text}<!-- /{tag} -->'
    if f'<!-- /{tag} -->' in t: t = re.sub(r'<!-- ' + tag + r' -->.*?<!-- /' + tag + r' -->', lambda m: new, t, flags=re.S)
    else: t = t.replace(f'<!-- {tag} -->', new, 1)
    open(p, 'w').write(t)
put('README.md', 'FLATCORPUS', ' ' + short + ' Details: [docs/VERIFICATION.md](docs/VERIFICATION.md).')
put('docs/VERIFICATION.md', 'V13WHATIF', ' Every dynamic-wave corpus model forced to KINWAVE that v1.2 left refused for an adverse conduit, rerun with FLAT (`tools/corpus_gate.py --features 16`, HEAD with loops, 120 s cap). ' + long)
p = os.path.join(R, 'app', 'swmm5-kw.md'); t = open(p).read()
t = re.sub(r'(- FLAT on the corpus what-if pass: ).*', lambda m: m.group(1) + short + ' (`results/v13_whatif.json`).', t)
t = t.replace('{FLATCORPUS}', short + ' (`results/v13_whatif.json`).')
open(p, 'w').write(t)
print(short)
