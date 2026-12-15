/* swmm5-transport: driver for EPA SWMM 5.2.4 compiled to wasm32-wasi (reactor), with the KW/SF
   extension and FLOW_ROUTING TRANSPORT (wasm/swmm524tr.wasm), or without them (wasm/swmm524.wasm).
   Same as swmm5-kw's kwengine.js plus opts.transport (1: route a KINWAVE file with Transport,
   0: keep it kinematic wave) and r.transport (swmm_getTransportStats v[0..8] or null). Needs @bjorn3/browser_wasi_shim (wasm/wasi-shim.iife.js sets globalThis.WasiShim).
     const e = new TREngine(await WebAssembly.compile(bytes));
     const r = await e.run(inpText, { split: 1, loop: 1, reverse: 0, totalDays }, frac => {}, () => false);
     // reverse: 1 reverses adverse conduits as dynamic wave does (engine v1.2 and later)
     // features: v1.3 options, a number or an array of names ('INLET', 'ENVELOPE', 'AREA_GATE',
     //   'DUMMY', 'FLAT', 'LOOP_SCOPE', 'WEIGHTED_CUTS', 'AITKEN', 'STRICT_KW', 'KW_STORAGE', 'HGL_CHECK')
     // flat: [length, slope] for FLAT, model units (engine defaults 10 and 0.001)
     // An option left undefined is not passed, so a ;;KW_OPTIONS line in [OPTIONS] may set it
     // (engine v1.3); split and loop are passed together when either is given.
     // r = { rc, stopped, rpt (latin1 text), out (Uint8Array), stats (swmm_getKwStats v[0..9] or null),
     //       statsEx (swmm_getKwStatsEx v[0..19] or null), ms }
   One fresh instance per run; files live in an in-memory preopened directory. A module built
   without the extension (wasm/swmm524.wasm) runs stock 5.2.4 and returns stats null. */
(function(root){
'use strict';
function TREngine(module){ this.module = module; }
var FEATURES = ['INLET', 'ENVELOPE', 'AREA_GATE', 'DUMMY', 'FLAT', 'LOOP_SCOPE', 'WEIGHTED_CUTS', 'AITKEN', 'STRICT_KW', 'KW_STORAGE', 'HGL_CHECK'];
function featureBits(f){
  if (typeof f === 'number') return f | 0;
  var b = 0; (Array.isArray(f) ? f : String(f).split(/[\s,]+/)).forEach(function(n){ var i = FEATURES.indexOf(String(n).toUpperCase()); if (i >= 0) b |= 1 << i; });
  return b;
}
TREngine.FEATURES = FEATURES; TREngine.featureBits = featureBits;
TREngine.prototype.run = function(inpText, opts, onProgress, shouldStop){
  var S = root.WasiShim, mod = this.module, enc = new TextEncoder();
  opts = opts || {}; onProgress = onProgress || function(){}; shouldStop = shouldStop || function(){ return false; };
  var dir = new Map([['m.inp', new S.File(enc.encode(inpText))]]);
  var fds = [new S.OpenFile(new S.File([])), S.ConsoleStdout.lineBuffered(function(){}), S.ConsoleStdout.lineBuffered(function(){}), new S.PreopenDirectory('.', dir)];
  var wasi = new S.WASI([], [], fds, { debug: false });
  return WebAssembly.instantiate(mod, { wasi_snapshot_preview1: wasi.wasiImport }).then(function(inst){
    wasi.initialize(inst);
    var ex = inst.exports, t0 = Date.now();
    function str(s){ var b = enc.encode(s + '\0'), p = ex.malloc(b.length); new Uint8Array(ex.memory.buffer, p, b.length).set(b); return p; }
    function read(name){ var f = dir.get(name); return f ? f.data : new Uint8Array(0); }
    if (ex.swmm_setKwOptions && (opts.split !== undefined || opts.loop !== undefined)) ex.swmm_setKwOptions(opts.split | 0, opts.loop | 0);
    if (ex.swmm_setKwReverse && opts.reverse !== undefined) ex.swmm_setKwReverse(opts.reverse | 0);
    if (ex.swmm_setTransport && opts.transport !== undefined) ex.swmm_setTransport(opts.transport | 0);
    if (ex.swmm_setKwFeatures && opts.features !== undefined) ex.swmm_setKwFeatures(featureBits(opts.features));
    if (ex.swmm_setKwFlat && opts.flat) ex.swmm_setKwFlat(+opts.flat[0] || 0, +opts.flat[1] || 0);
    var pIn = str('m.inp'), pRpt = str('m.rpt'), pOut = str('m.out'), pEl = ex.malloc(16), pSt = ex.malloc(160);
    var rc = ex.swmm_open(pIn, pRpt, pOut), started = false, stopped = false, opened = (rc === 0);
    function finish(){
      var stats = null, statsEx = null, transport = null;
      try { if (opened) { ex.swmm_end();
        if (ex.swmm_getKwStats) { ex.swmm_getKwStats(pSt); stats = Array.from(new Float64Array(ex.memory.buffer, pSt, 10)); }
        if (ex.swmm_getKwStatsEx) { ex.swmm_getKwStatsEx(pSt, 20); statsEx = Array.from(new Float64Array(ex.memory.buffer, pSt, 20)); }
        if (ex.swmm_getTransportStats) { ex.swmm_getTransportStats(pSt, 9); transport = Array.from(new Float64Array(ex.memory.buffer, pSt, 9)); }
        ex.swmm_report(); } } catch (e) {}
      try { ex.swmm_close(); } catch (e) {}
      return { rc:rc, stopped:stopped, rpt:new TextDecoder('latin1').decode(read('m.rpt')), out:read('m.out'), stats:stats, statsEx:statsEx, transport:transport, ms:Date.now() - t0 };
    }
    if (rc) return finish();
    rc = ex.swmm_start(1); started = !rc;
    if (rc) return finish();
    var totalDays = opts.totalDays || 0;
    return new Promise(function(resolve){
      function chunk(){
        var t1 = Date.now(), el = 1;
        try {
          while (Date.now() - t1 < 28) {
            rc = ex.swmm_step(pEl);
            el = new Float64Array(ex.memory.buffer, pEl, 1)[0];
            if (rc || el <= 0) break;
          }
        } catch (e) { rc = rc || -1; el = 0; }
        if (shouldStop()) { stopped = true; resolve(finish()); return; }
        if (el > 0 && !rc) { if (totalDays > 0) onProgress(Math.min(1, el / totalDays)); setTimeout(chunk, 0); return; }
        onProgress(1); resolve(finish());
      }
      chunk();
    });
  });
};
root.TREngine = TREngine;
})(typeof window !== 'undefined' ? window : globalThis);
