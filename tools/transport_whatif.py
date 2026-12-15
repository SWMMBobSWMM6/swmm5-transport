#!/usr/bin/env python3
"""Corpus what-if for swmm5-transport: every model whose file says DYNWAVE is
run three ways by the same engine build (trswmm):

  dw   as written (DYNWAVE)
  kw   forced to KINWAVE with the KW/SF extension on (split HEAD, loops iterated)
  tr   forced to TRANSPORT (its defaults: split HEAD, loops iterated)

and the record keeps, for each: return code, ERROR numbers, routing continuity,
system outfall volume and peak flow, flooding loss, wall time, and for tr the
Transport statistics line. Resumable.

  transport_whatif.py TRSWMM CORPUS_DIR LIST RESULTS.jsonl [--exclude FILE] [--timeout S] [--jobs N]
"""
import argparse, json, os, re, resource, subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed

ap = argparse.ArgumentParser()
ap.add_argument('exe'); ap.add_argument('corpus'); ap.add_argument('list'); ap.add_argument('results')
ap.add_argument('--exclude'); ap.add_argument('--timeout', type=float, default=120)
ap.add_argument('--jobs', type=int, default=2)
a = ap.parse_args()
EXE = os.path.abspath(a.exe); C = os.path.abspath(a.corpus)

def limits():
    resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 30, 1 << 30))

def routing_of(path):
    sec = None
    for line in open(path, encoding='latin-1'):
        s = line.split(';', 1)[0].strip()
        if not s: continue
        if s.startswith('['): sec = s.upper(); continue
        if sec == '[OPTIONS]':
            p = s.split()
            if len(p) >= 2 and p[0].upper() == 'FLOW_ROUTING': return p[1].upper()
    return 'KINWAVE'

def force_copy(inp, method):
    lines = open(inp, encoding='latin-1').read().split('\n'); sec = ''; at = -1; done = False
    for i, raw in enumerate(lines):
        s = raw.split(';', 1)[0].strip()
        if not s: continue
        if s.startswith('['): sec = s.upper(); at = i if sec == '[OPTIONS]' else at; continue
        if sec == '[OPTIONS]' and s.split()[0].upper() == 'FLOW_ROUTING':
            lines[i] = 'FLOW_ROUTING         ' + method; done = True; break
    if not done:
        if at >= 0: lines.insert(at + 1, 'FLOW_ROUTING         ' + method)
        else: lines = ['[OPTIONS]', 'FLOW_ROUTING         ' + method, ''] + lines
    fd, path = tempfile.mkstemp(prefix='.trwhatif_', suffix='.inp', dir=os.path.dirname(inp)); os.close(fd)
    open(path, 'w', encoding='latin-1').write('\n'.join(lines)); return path

NUM = r'(-?[\d.]+(?:e[+-]?\d+)?|-?nan|-?inf)'
def parse(rpt):
    try: t = open(rpt, encoding='latin-1').read()
    except OSError: return {}
    r = dict(errors=sorted(set(int(x) for x in re.findall(r'ERROR (\d+)', t))))
    i = t.find('Flow Routing Continuity')
    if i >= 0:
        seg = t[i:i + 2000]
        m = re.search(r'Continuity Error \(%\) \.+\s+' + NUM, seg); r['cont'] = m.group(1) if m else None
        m = re.search(r'External Inflow \.+\s+' + NUM, seg); r['ext_in'] = m.group(1) if m else None
        m = re.search(r'Flooding Loss \.+\s+' + NUM, seg); r['flood'] = m.group(1) if m else None
        m = re.search(r'External Outflow \.+\s+' + NUM, seg); r['ext_out'] = m.group(1) if m else None
    m = re.search(r'\n\s*System\s+' + NUM + r'\s+' + NUM + r'\s+' + NUM + r'\s+' + NUM, t)
    if m: r['sys_peak'] = m.group(3); r['sys_vol'] = m.group(4)
    return r

def run(inp, env):
    with tempfile.TemporaryDirectory() as d:
        rpt, out = os.path.join(d, 'm.rpt'), os.path.join(d, 'm.out')
        t0 = time.perf_counter(); so = ''
        try:
            p = subprocess.run([EXE, inp, rpt, out], cwd=os.path.dirname(inp), env=env, capture_output=True,
                               text=True, errors='replace', timeout=a.timeout, preexec_fn=limits)
            rc = p.returncode; so = p.stdout
        except subprocess.TimeoutExpired:
            rc = 'timeout'
        r = dict(rc=rc, t=round(time.perf_counter() - t0, 3))
        r.update(parse(rpt))
        m = re.search(r'transport (.*)', so)
        if m: r['tr'] = m.group(1)
        return r

def one(inp):
    rec = dict(inp=os.path.relpath(inp, C), routing_in_file=routing_of(inp))
    base = {k: v for k, v in os.environ.items() if not k.startswith('KW')}
    rec['dw'] = run(inp, base)
    for tag, method, env in (('kw', 'KINWAVE', dict(KWSPLIT='1', KWLOOP='1')), ('tr', 'TRANSPORT', {})):
        cp = force_copy(inp, method)
        try: rec[tag] = run(cp, dict(base, **env))
        finally:
            try: os.remove(cp)
            except OSError: pass
    return rec

models = [os.path.join(C, l.strip()) for l in open(a.list) if l.strip()]
if a.exclude:
    ex = {os.path.join(C, l.strip()) for l in open(a.exclude) if l.strip()}
    models = [m for m in models if m not in ex]
models = [m for m in models if routing_of(m) == 'DYNWAVE']
done = set()
if os.path.exists(a.results):
    for l in open(a.results):
        try: done.add(json.loads(l)['inp'])
        except Exception: pass
todo = [m for m in models if os.path.relpath(m, C) not in done]
print('%d models, %d done, %d to run' % (len(models), len(done), len(todo)), flush=True)
n = 0
with open(a.results, 'a') as fo, ThreadPoolExecutor(a.jobs) as px:
    futs = [px.submit(one, m) for m in todo]
    for f in as_completed(futs):
        fo.write(json.dumps(f.result()) + '\n'); fo.flush(); n += 1
        if n % 100 == 0: print(n, flush=True)
