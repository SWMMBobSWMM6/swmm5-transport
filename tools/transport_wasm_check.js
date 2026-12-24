// wasm/swmm524tr.wasm against a native musl build of the same source, .out byte for byte.
//   musl-gcc -O2 -w -Isrc/solver -Isrc/solver/include src/solver/*.c tools/kwmain.c -lm -o trswmm-musl
//   node tools/transport_wasm_check.js trswmm-musl model1.inp ...
// Four settings per network: as written; HEAD + loops; HEAD + loops with STRICT_KW, KW_STORAGE and
// ENVELOPE; Transport asked for by the caller (which moves only KINWAVE files).
const fs = require('fs'), os = require('os'), path = require('path'), { spawnSync } = require('child_process');
const R = path.join(__dirname, '..'), exe = path.resolve(process.argv[2]), models = process.argv.slice(3);
eval(fs.readFileSync(path.join(R, 'wasm/wasi-shim.iife.js'), 'utf8'));
require(path.join(R, 'wasm/trengine.js'));
const F = 'STRICT_KW,KW_STORAGE,ENVELOPE';
const MODES = [
  ['as written', {}, {}],
  ['HEAD, loops', { split: 1, loop: 1 }, { KWSPLIT: '1', KWLOOP: '1' }],
  ['HEAD, loops, ' + F, { split: 1, loop: 1, features: F }, { KWSPLIT: '1', KWLOOP: '1', KWFEATURES: F }],
  ['TRANSPORT', { transport: 1 }, { KWTRANSPORT: '1' }]];
(async () => {
  const T = fs.mkdtempSync(path.join(os.tmpdir(), 'trc-'));
  const E = new TREngine(new WebAssembly.Module(fs.readFileSync(path.join(R, 'wasm/swmm524tr.wasm'))));
  let same = 0, n = 0, empty = 0;
  for (const f of models) for (const [name, opts, env] of MODES) {
    const rpt = path.join(T, 'n.rpt'), out = path.join(T, 'n.out');
    fs.rmSync(out, { force: true });
    spawnSync(exe, [path.resolve(f), rpt, out], { env, stdio: 'ignore' });
    const a = fs.existsSync(out) ? fs.readFileSync(out) : Buffer.alloc(0);
    const b = Buffer.from((await E.run(fs.readFileSync(f, 'latin1'), opts)).out);
    n++; if (!a.length) empty++;
    if (Buffer.compare(a, b) === 0) same++; else console.log('DIFF', f, name, a.length, b.length);
  }
  console.log(`swmm524tr.wasm vs native musl: ${same}/${n} .out files byte-identical, ${models.length} networks (${empty} runs refused by both write none)`);
  fs.rmSync(T, { recursive: true, force: true });
  process.exitCode = same === n ? 0 : 1;
})();
