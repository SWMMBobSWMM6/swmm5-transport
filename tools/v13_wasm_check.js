// Engine v1.3 in WebAssembly against the native musl build of the same source, byte for byte,
// with every v1.3 option on its own and all together, on the v1.3 test networks and the
// shipped kinematic-wave networks; plus a ;;KW_OPTIONS file run with no caller settings.
//   node tools/v13_wasm_check.js <build-dir> [wasm file]
// <build-dir> must hold kwswmm-musl. The wasm defaults to <build-dir>/swmm524kw.wasm.
const fs = require('fs'), os = require('os'), path = require('path'), { execFileSync } = require('child_process');
const R = path.join(__dirname, '..'), B = path.resolve(process.argv[2]);
const W = process.argv[3] ? path.resolve(process.argv[3]) : path.join(B, 'swmm524kw.wasm');
eval(fs.readFileSync(path.join(R, 'wasm/wasi-shim.iife.js'), 'utf8'));
require(path.join(R, 'wasm/kwengine.js'));
const T = fs.mkdtempSync(path.join(os.tmpdir(), 'kw13-'));
function native(f, env) {
  const rpt = path.join(T, 'n.rpt'), out = path.join(T, 'n.out');
  try { fs.unlinkSync(out); } catch (e) {}
  try { execFileSync(path.join(B, 'kwswmm-musl'), [f, rpt, out], { env, stdio: 'ignore' }); } catch (e) {}
  return fs.existsSync(out) ? fs.readFileSync(out) : Buffer.alloc(0);
}
const nets = fs.readdirSync(path.join(R, 'tests/v13')).filter(f => f.endsWith('.inp')).map(f => path.join(R, 'tests/v13', f))
  .concat(['chain30', 'chain34', 'loop', 'loopactive', 'split', 'storage', 'diamond', 'braid'].map(n => path.join(R, 'models', n + '.inp')));
(async () => {
  const KW = new KWEngine(new WebAssembly.Module(fs.readFileSync(W)));
  let same = 0, n = 0, bad = [];
  for (const f of nets) {
    const inp = fs.readFileSync(f, 'latin1');
    const rev = /adverse/.test(f) ? 1 : 0;
    const settings = [];
    if (/pragma/.test(f)) settings.push({});                         // the file's own ;;KW_OPTIONS line
    for (let b = 1; b <= 1024; b <<= 1) settings.push({ split: 1, loop: 1, reverse: rev, features: b });
    settings.push({ split: 1, loop: 1, reverse: rev, features: 768 }, { split: 3, loop: 1, reverse: rev, features: 4 },
                  { split: 1, loop: 1, reverse: rev, features: 2047 }, { split: 1, loop: 1, reverse: 0, features: 16, flat: [12, 0.002] });
    for (const s of settings) {
      const env = {};
      if (s.split !== undefined) { env.KWSPLIT = String(s.split); env.KWLOOP = String(s.loop); env.KWREVERSE = String(s.reverse); }
      if (s.features !== undefined) env.KWFEATURES = String(s.features);
      if (s.flat) env.KWFLAT = s.flat.join(',');
      fs.writeFileSync(path.join(T, 'm.inp'), inp, 'latin1');
      const r = await KW.run(inp, s), a = Buffer.from(r.out), b = native(path.join(T, 'm.inp'), env);
      n++;
      if (a.length > 0 && Buffer.compare(a, b) === 0) same++;
      else bad.push(path.basename(f) + ' ' + JSON.stringify(s) + ` wasm ${a.length} B, native ${b.length} B`);
    }
  }
  bad.forEach(x => console.log('DIFF', x));
  console.log(`v1.3 wasm (${path.basename(W)}) vs native musl, v1.3 options: ${same}/${n} .out files byte-identical on ${nets.length} networks`);
  fs.writeFileSync(path.join(R, 'results', 'v13_wasm.json'), JSON.stringify({ wasm: W, networks: nets.map(f => path.relative(R, f)), runs: n, identical: same, differences: bad }, null, 1));
  fs.rmSync(T, { recursive: true, force: true });
  process.exitCode = same === n ? 0 : 1;
})();
