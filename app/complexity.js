// How complex is swmm5-transport, on the SWMM App Complexity Meter's scale (HydroCouple = 100).
//   node app/complexity.js        writes results/complexity-transport.json, read by app/tr_build.py and app/docx.js
// Analyzer: tools/meter/meter-core.js (the Meter's own core, copied from the Meter page
// https://claude.ai/artifact/LkChM9gVnmhNpZcX5Lo55m, script #sacm-core); baseline HC-2026-11-10-h.
// Measured: own = what this work adds; shipped = own plus the whole SWMM5 engine it extends (src/solver);
// page = the page's hand-written code alone (app/tr_app.js, app/shell.html).
// Left out: compiled wasm, the WASI shim (third party), dist/ (generated), test networks and results (data).
const fs = require('fs'), path = require('path');
const R = path.join(__dirname, '..');
const SACM = require(path.join(R, 'tools', 'meter', 'meter-core.js'));
const BASELINE = { id: 'HC-2026-11-10-h', anchor: { bulk: 6607205, branches: 123080, routines: 38818, checks: 27339, stack: 31.573, dependencies: 77, formats: 43, swmm: 226 } };
const own = ['src/solver/tranrout.c', 'tools/transport_null.py', 'tools/transport_whatif.py', 'tools/transport_summary.py',
  'tests/transport/harness.py', 'app/data.py', 'app/figures.py', 'app/tr_build.py', 'app/docx.js', 'app/complexity.js',
  'app/tr_app.js', 'app/shell.html', 'wasm/trengine.js'];
const solver = fs.readdirSync(path.join(R, 'src/solver')).filter(f => /\.(c|h)$/.test(f)).map(f => 'src/solver/' + f)
  .concat(fs.readdirSync(path.join(R, 'src/solver/include')).map(f => 'src/solver/include/' + f));
function measure(label, rel) {
  const files = rel.filter((r, i, a) => a.indexOf(r) === i).filter(r => SACM.isCandidate(r)).map(r => ({ path: r, text: fs.readFileSync(path.join(R, r), 'latin1') }));
  const res = SACM.analyzeSet(files, {});
  const g = SACM.grade(res.measure, BASELINE.anchor, null, SACM.POINTS_PER_DECADE, 'soft');
  return { label, files: files.length, total: +g.total.toFixed(1), groups: Object.fromEntries(Object.entries(g.groups).map(([k, v]) => [k, +v.toFixed(1)])),
    rows: g.rows.map(r => ({ key: r.key, name: r.name, value: +(+r.value).toFixed(3), anchor: r.anchor, score: +r.score.toFixed(1) })) };
}
const D = JSON.parse(fs.readFileSync(path.join(R, 'app/data/app-data.json'), 'utf8'));
const printed = D.cases.reduce((a, c) => a + Object.values(c.s4).reduce((b, s) => b + s.length, 0), 0);
const out = { analyzer: SACM.VERSION, baseline: BASELINE.id, date: new Date().toISOString().slice(0, 10),
  own: measure('what this work adds', own), shipped: measure('own plus the SWMM5 engine it extends', own.concat(solver)), page: measure('the page\'s own code', ['app/tr_app.js', 'app/shell.html']),
  carries: [['Routing methods in one WebAssembly engine', '3 (TRANSPORT, KINWAVE + KW/SF, DYNWAVE)'], ['Test networks with SWMM 4.4H printed hydrographs', String(D.cases.length)],
    ['SWMM 4.4H printed values carried', printed.toLocaleString('en-US')], ['SWMM5 example models', String(D.models.length)], ['Tabs', '5 (Run, Verify, Corpus, About, Doc)'],
    ['Doc figures', '7'], ['Corpus models in the what-if', D.corpus.models.toLocaleString('en-US')], ['Test scripts', '4 (harness, null effect, what-if, summary)']] };
fs.writeFileSync(path.join(R, 'results', 'complexity-transport.json'), JSON.stringify(out, null, 1));
for (const k of ['own', 'shipped', 'page']) console.log(k, out[k].files, 'files, index', out[k].total, JSON.stringify(out[k].groups));
