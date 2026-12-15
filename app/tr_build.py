"""Build dist/swmm5-transport.html from app/shell.html, app/tr_app.js, the engine and the data.
  python3 app/tr_build.py
Needs: wasm/swmm524tr.wasm, wasm/wasi-shim.iife.js, wasm/trengine.js, app/data/app-data.json,
app/doc/figs.json, app/doc/essay.json, results/complexity-transport.json, and swmm5-kw's
dist/swmm5-kw.html for its stylesheet (the theme tokens and components are shared)."""
import base64, datetime, hashlib, html, json, os, re
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rd = lambda p: open(os.path.join(R, p), encoding='utf-8').read()
E = json.loads(rd('app/doc/essay.json'))
FIGS = json.loads(rd('app/doc/figs.json'))
CX = json.loads(rd('results/complexity-transport.json'))
wasm = open(os.path.join(R, 'wasm/swmm524tr.wasm'), 'rb').read()
sha = hashlib.sha256(wasm).hexdigest()

# ---- the essay as HTML (the .docx is built from the same essay.json by app/docx.js)
def p(s): return f'<p>{html.escape(s)}</p>'
def fig(fid, cap=None):
    f = FIGS[fid]
    return f'<figure><div class="chartbox">{f["app"]}</div><figcaption>{html.escape(cap or f["caption"])}</figcaption></figure>'
PLACE = {'fig-mechanism': 2, 'fig-math': 2, 'fig-limits': 4, 'fig-datapath': 1, 'fig-result': 3, 'fig-compare': 4, 'fig-corpus': 6}
def section(h, s, body):
    return f'<h2>{html.escape(h)}</h2><p class="one">{html.escape(s)}</p>' + body
def complexity_box():
    o, sh, pg = CX['own'], CX['shipped'], CX['page']
    rows = ''.join(f'<tr><td>{html.escape(r["name"])}</td><td class="num">{r["value"]:,}</td><td class="num">{r["anchor"]:,}</td><td class="num">{r["score"]}</td></tr>' for r in o['rows'])
    g = o['groups']
    carry = CX['carries']
    return (f'<div class="cbox"><p><b>Complexity index {o["total"]}</b> on the SWMM App Complexity Meter, where the HydroCouple GitHub organization is 100. '
            f'The first table gives its four parts. '
            f'Measured on the {o["files"]} files this work adds (tranrout.c, the test and corpus scripts, the app\'s sources). '
            f'With the whole SWMM5 engine it extends, the index is {sh["total"]}. The page\'s own code alone scores {pg["total"]}.</p>'
            f'<div class="tablewrap"><table class="t"><thead><tr><th>Part</th><th class="num">Score</th></tr></thead><tbody>' + ''.join(f'<tr><td>{k}</td><td class="num">{g[v]}</td></tr>' for k, v in [('Size','size'),('Structure','structure'),('Test evidence','tests'),('SWMM vocabulary','swmm')]) + '</tbody></table></div>'
            f'<div class="tablewrap" style="margin-top:10px"><table class="t"><thead><tr><th>Count</th><th class="num">This work</th><th class="num">HydroCouple</th><th class="num">Score</th></tr></thead><tbody>{rows}</tbody></table></div>'
            f'<div class="tablewrap" style="margin-top:10px"><table class="t"><tbody>' + ''.join(f'<tr><td>{html.escape(k)}</td><td class="num">{html.escape(str(v))}</td></tr>' for k, v in carry) + '</tbody></table></div>'
            f'<p class="small" style="margin-top:10px">Analyzer {CX["analyzer"]}, baseline {CX["baseline"]}, measured {CX["date"]}. The index measures how much program there is, not whether it is right. '
            f'The scale is logarithmic, 25 points per factor of ten. Left out: the compiled WebAssembly, the WASI shim, the generated page and the test networks. '
            f'Most checks here run as scripts that compare numbers, so they leave few test markers for the analyzer to count.</p></div>')
def essay_html():
    S = E['summaries']
    out = [f'<h1>{html.escape(E["title"])}</h1><p class="deck">{html.escape(E["subtitle"])}<br>{html.escape(E["byline"])}</p>']
    out.append(section('What is unique about this app', 'As far as we know, it is the only engine that runs Transport\'s conduit routing with SWMM5\'s objects around it.', ''.join(p(x) for x in E['unique'])))
    out.append(f'<div class="ess-sum"><h3>In one sentence</h3><p>{html.escape(S["one_sentence"])}</p><h3>In one paragraph</h3><p>{html.escape(S["one_paragraph"])}</p></div>')
    out.append(section(f'{len(E["questions"])} questions to answer before you read on', 'Work out an answer to each before reading further.',
                       p(E['questions_intro']) + '<ol class="qs">' + ''.join(f'<li>{html.escape(q["q"])}</li>' for q in E['questions']) + '</ol>'))
    page = ''
    img = S['one_page_image']
    for i, para in enumerate(S['one_page']):
        page += p(para)
        if i == img['after']: page += fig(img['figure'], img['caption'])
    out.append(f'<div class="ess-sum"><h3>In one page</h3>{page}</div>')
    for sec in E['sections']:
        body = ''
        figs = sec.get('figures', [])
        for i, para in enumerate(sec['body']):
            body += p(para)
            for f in figs:
                if PLACE.get(f) == i: body += fig(f)
        for f in figs:
            if PLACE.get(f, 0) >= len(sec['body']): body += fig(f)
        if sec.get('related'):
            body += '<ul>' + ''.join(f'<li><a href="{r["url"]}" target="_blank" rel="noopener">{html.escape(r["name"])}</a>. {html.escape(r["why"])}</li>' for r in E['related']) + '</ul>'
        out.append(section(sec['h'], sec['s'], body))
    out.append(section('Answers to the opening questions', 'Each answer rests on a number in the essay above.',
                       ''.join(f'<p><b>{html.escape(q["q"])}</b></p>{p(q["a"])}' for q in E['questions'])))
    out.append(section('How complex is this app', f'It scores {CX["own"]["total"]} on the SWMM App Complexity Meter, where HydroCouple is 100.', complexity_box()))
    out.append(f'<p>Run it yourself: <a href="{E["run_link"]}" target="_blank" rel="noopener">{E["run_link"]}</a></p>')
    return '\n'.join(out)

# ---- the stylesheet shared with swmm5-kw's page
kw = rd('dist/swmm5-kw.html')
kwcss = kw[kw.index('<style>') + 7: kw.index('</style>')]
shell = rd('app/shell.html')
data = rd('app/data/app-data.json')
figs_small = json.dumps({k: {'app': v['app'], 'caption': v['caption']} for k, v in FIGS.items() if k == 'fig-corpus'})
appjs = rd('app/tr_app.js').replace('{{WASMSHA}}', sha)
rep = {
    '{{KWCSS}}': kwcss, '{{BUILD}}': datetime.date.today().isoformat() + ' wasm ' + sha[:12],
    '{{WASM}}': base64.b64encode(wasm).decode(), '{{DATA}}': data.replace('</', '<\\/'), '{{FIGS}}': figs_small.replace('</', '<\\/'),
    '{{SHIM}}': rd('wasm/wasi-shim.iife.js'), '{{ENGINE}}': rd('wasm/trengine.js'), '{{APPJS}}': appjs, '{{ESSAY}}': essay_html(), '{{APPMD}}': rd('dist/swmm5-transport.md').replace('</script', '<\\/script')}
out = shell
for k, v in rep.items():
    assert k in out, k
    out = out.replace(k, v)
assert '{{' not in out.replace('{{WASMSHA}}', ''), re.findall(r'\{\{\w+\}\}', out)
os.makedirs(os.path.join(R, 'dist'), exist_ok=True)
open(os.path.join(R, 'dist', 'swmm5-transport.html'), 'w', encoding='utf-8').write(out)
print('dist/swmm5-transport.html', len(out), 'bytes, wasm sha256', sha)
