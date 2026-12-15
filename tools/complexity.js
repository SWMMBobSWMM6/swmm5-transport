// How complex is swmm5-kw, on the SWMM App Complexity Meter's scale (the HydroCouple GitHub
// organization = 100). Writes results/complexity.json, which the Doc essay's closing box reads.
//   node tools/complexity.js
// The analyzer is the Meter's own meter-core.js 1.7.0 (tools/meter/, copied with one comment line added from the
// Meter page, https://claude.ai/artifact/LkChM9gVnmhNpZcX5Lo55m, script #sacm-core); the anchor is
// that page's current baseline HC-2026-11-10-h. Three source sets are measured:
//   own      the code this repository adds: kwmod.c, tools/, app/ sources, wasm/kwengine.js, tests
//   shipped  own plus the EPA 5.2.4 solver it extends (src/solver), i.e. the engine as shipped
//   epa      stock EPA 5.2.4 src/solver alone, from the build's pristine tree, for comparison
// Left out: compiled wasm, the bundled WASI shim (third party), dist/ (generated), app/doc/out/,
// results, docs and the .inp networks (data, not code).
const fs = require('fs'), path = require('path'), { execSync } = require('child_process');
const R = path.join(__dirname, '..');
const SACM = require(path.join(__dirname, 'meter', 'meter-core.js'));
const BASELINE = { id: 'HC-2026-11-10-h', anchor: { bulk: 6607205, branches: 123080, routines: 38818, checks: 27339, stack: 31.573, dependencies: 77, formats: 43, swmm: 226 } };
const git = a => execSync('git ' + a, { cwd: R }).toString().split('\n').filter(Boolean);
const own = git('ls-files src/solver/kwmod.c tools app wasm/kwengine.js tests/app tests/regulators tests/owa_user tests/fanout tests/findings')
  .filter(f => !f.startsWith('app/doc/out') && !f.startsWith('tools/meter/'));
const epaTracked = git('ls-files src/solver').filter(f => f !== 'src/solver/kwmod.c');
function measure(label, root, rel) {
  const files = rel.filter(r => SACM.isCandidate(r)).map(r => ({ path: r, text: fs.readFileSync(path.join(root, r), 'latin1') }));
  const res = SACM.analyzeSet(files, {});
  const g = SACM.grade(res.measure, BASELINE.anchor, null, SACM.POINTS_PER_DECADE, 'soft');
  return { label, files: files.length, total: +g.total.toFixed(1), groups: Object.fromEntries(Object.entries(g.groups).map(([k, v]) => [k, +v.toFixed(1)])),
           rows: g.rows.map(r => ({ key: r.key, name: r.name, value: +(+r.value).toFixed(3), anchor: r.anchor, score: +r.score.toFixed(1) })) };
}
const out = { analyzer: SACM.VERSION, baseline: BASELINE.id, date: new Date().toISOString().slice(0, 10),
  own: measure('code this repository adds', R, own),
  shipped: measure('the engine as shipped (EPA 5.2.4 solver + extension) and the repository\'s own code', R, own.concat(epaTracked, ['src/solver/kwmod.c']).filter((v, i, a) => a.indexOf(v) === i)) };
const pristine = path.join(R, 'build', 'kw', 'epa-v5.2.4');
if (fs.existsSync(pristine)) out.epa = measure('stock EPA SWMM 5.2.4 src/solver', pristine, execSync('find src/solver -type f', { cwd: pristine }).toString().split('\n').filter(Boolean).sort());
fs.writeFileSync(path.join(R, 'results', 'complexity.json'), JSON.stringify(out, null, 1));
for (const k of ['own', 'shipped', 'epa']) if (out[k]) console.log(k, out[k].files, 'files, index', out[k].total, JSON.stringify(out[k].groups));
