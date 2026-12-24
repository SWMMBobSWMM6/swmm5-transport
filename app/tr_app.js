/* swmm5-transport app: one WebAssembly build of EPA SWMM 5.2.4 + KW/SF v1.3.1 + FLOW_ROUTING TRANSPORT,
   run as TRANSPORT, KINWAVE (KW/SF HEAD + loops) and DYNWAVE side by side, with SWMM 4.4H's printed
   hydrographs for the eleven test networks. Engines run on the main thread in ~28 ms slices. */
'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const DATA = JSON.parse($('#app-data').textContent);
const FIGS = JSON.parse($('#figs-data').textContent);
const WASM_SHA = '{{WASMSHA}}';
const ENG = [
  { key: 'tr', name: 'TRANSPORT', route: 'TRANSPORT', opts: {}, color: '--tr', dash: '', w: 2.3, on: '#onTR' },
  { key: 'kw', name: 'KINWAVE', route: 'KINWAVE', opts: { split: 1, loop: 1 }, color: '--kwc', dash: '2 4', w: 1.9, on: '#onKW' },
  { key: 'dw', name: 'DYNWAVE', route: 'DYNWAVE', opts: {}, color: '--dw', dash: '7 5', w: 1.9, on: '#onDW' }];
const TO_CMS = [0.0283168, 6.30902e-5, 0.0438126, 1, 0.001, 0.0115741];
const FT = 0.3048;
let MOD = null, CUR = null, RUN = null, BUSY = false, STOP = false, UNITS = 'si', LIVE = {};

function toast(msg) { const t = document.createElement('div'); t.className = 'toast'; t.textContent = msg; document.body.appendChild(t); setTimeout(() => t.remove(), 2600); }
function fmt(x, d = 3) { if (x == null || !isFinite(x)) return '–'; const a = Math.abs(x); if (a !== 0 && (a < 1e-3 || a >= 1e6)) return x.toExponential(2); return x.toFixed(d); }
function cssv(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
let DL = null;
(async () => { try { if (window.claude && typeof window.claude.use === 'function') DL = await window.claude.use('downloads'); } catch (_) { DL = null; } })();
const DLOK = new Set('gif png jpg jpeg webp mp4 webm txt json md docx csv html svg pdf zip'.split(' '));
async function save(name, blob) {
  if (DL) {
    const ext = (name.split('.').pop() || '').toLowerCase();
    const fn = DLOK.has(ext) ? name : name + '.txt'; // the artifact viewer refuses .inp and .rpt; the text is unchanged
    try { await DL.save({ filename: fn, data: blob }); } catch (e) { if (!e || (e.code !== 'declined' && e.code !== 'rate_limited')) anchorSave(name, blob); }
    return;
  }
  anchorSave(name, blob);
}
function anchorSave(name, blob) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500); }
function b64bytes(id) { const s = $(id).textContent.trim(), bin = atob(s), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; }
async function sha256(u8) { try { const h = await crypto.subtle.digest('SHA-256', u8); return [...new Uint8Array(h)].map(b => b.toString(16).padStart(2, '0')).join(''); } catch (e) { return null; } }

/* ---------------------------------------------------------------- theme, units, tabs */
let THEME_PREF = 'dark';
const prefersDark = () => { try { return matchMedia('(prefers-color-scheme: dark)').matches; } catch (e) { return true; } };
function applyTheme(pref) {
  THEME_PREF = (pref === 'light' || pref === 'auto') ? pref : 'dark';
  const t = THEME_PREF === 'auto' ? (prefersDark() ? 'dark' : 'light') : THEME_PREF;
  document.documentElement.setAttribute('data-theme', t);
  $$('#theme-toggle button').forEach(b => b.classList.toggle('on', b.dataset.t === THEME_PREF));
  try { localStorage.setItem('swmm5tr_theme', THEME_PREF); } catch (e) {}
  drawChart();
}
$$('#theme-toggle button').forEach(b => b.addEventListener('click', () => applyTheme(b.dataset.t)));
try { matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (THEME_PREF === 'auto') applyTheme('auto'); }); } catch (e) {}
function applyUnits(u) {
  UNITS = u === 'us' ? 'us' : 'si';
  $$('#unit-toggle button').forEach(b => b.classList.toggle('on', b.dataset.u === UNITS));
  renderSummary(); drawChart(); renderTiles();
}
$$('#unit-toggle button').forEach(b => b.addEventListener('click', () => applyUnits(b.dataset.u)));
function showView(v) {
  $$('.view').forEach(s => { s.hidden = s.id !== 'view-' + v; });
  $$('#tablist button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.view === v)));
  if (v === 'run') drawChart();
}
$$('#tablist button').forEach(b => b.addEventListener('click', () => showView(b.dataset.view)));

/* ---------------------------------------------------------------- units */
const U = {
  flow: () => UNITS === 'si' ? 'm³/s' : 'cfs', len: () => UNITS === 'si' ? 'm' : 'ft',
  vol: () => UNITS === 'si' ? 'm³' : 'ft³', vel: () => UNITS === 'si' ? 'm/s' : 'ft/s'
};
function flowTo(x, fu) { const cms = x * TO_CMS[fu]; return UNITS === 'si' ? cms : cms / TO_CMS[0]; }
function lenTo(x, fu) { const m = fu < 3 ? x * FT : x; return UNITS === 'si' ? m : m / FT; }
function volTo(m3) { return UNITS === 'si' ? m3 : m3 / Math.pow(FT, 3); }

/* ---------------------------------------------------------------- input text */
function forceRouting(text, method) {
  const L = text.split(/\r?\n/); let sec = '', optAt = -1;
  for (let i = 0; i < L.length; i++) {
    const s = L[i].split(';')[0].trim(); if (!s) continue;
    if (s[0] === '[') { sec = s.toUpperCase(); if (sec === '[OPTIONS]') optAt = i; continue; }
    if (sec === '[OPTIONS]' && /^FLOW_ROUTING\s/i.test(s)) { L[i] = 'FLOW_ROUTING         ' + method; return L.join('\n'); }
  }
  if (optAt >= 0) { L.splice(optAt + 1, 0, 'FLOW_ROUTING         ' + method); return L.join('\n'); }
  return '[OPTIONS]\nFLOW_ROUTING         ' + method + '\n\n' + L.join('\n');
}
function optionOf(text, key) {
  let sec = '';
  for (const raw of text.split(/\r?\n/)) {
    const s = raw.split(';')[0].trim(); if (!s) continue;
    if (s[0] === '[') { sec = s.toUpperCase(); continue; }
    if (sec === '[OPTIONS]') { const p = s.split(/\s+/); if (p[0].toUpperCase() === key) return p.slice(1).join(' '); }
  }
  return null;
}
function durationDays(text) {
  const d = s => { const m = /(\d+)\/(\d+)\/(\d+)/.exec(s || ''); return m ? Date.UTC(+m[3], +m[1] - 1, +m[2]) : null; };
  const t = s => { const p = String(s || '0').split(':').map(Number); return ((p[0] || 0) * 3600 + (p[1] || 0) * 60 + (p[2] || 0)) * 1000; };
  const a = d(optionOf(text, 'START_DATE')), b = d(optionOf(text, 'END_DATE'));
  if (a == null || b == null) return 0;
  return Math.max(0, (b + t(optionOf(text, 'END_TIME')) - a - t(optionOf(text, 'START_TIME'))) / 864e5);
}

/* ---------------------------------------------------------------- output readers */
function readOut(u8) {
  if (!u8 || u8.length < 64) return null;
  const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength), n = u8.length, I = o => dv.getInt32(o, true);
  if (I(0) !== 516114522 || I(n - 4) !== 516114522) return null;
  const nSub = I(12), nNode = I(16), nLink = I(20), nPoll = I(24), flowUnits = I(8);
  const idPos = I(n - 24), propPos = I(n - 20), outPos = I(n - 16), nP = I(n - 12);
  const dec = new TextDecoder('latin1'); let o = idPos;
  const rd = () => { const L = I(o); o += 4; const s = dec.decode(u8.subarray(o, o + L)); o += L; return s; };
  const subs = [], nodes = [], links = [];
  for (let i = 0; i < nSub; i++) subs.push(rd());
  for (let i = 0; i < nNode; i++) nodes.push(rd());
  for (let i = 0; i < nLink; i++) links.push(rd());
  o = propPos;
  const ns = I(o); o += 4 + 4 * ns + 4 * ns * nSub;
  const nn = I(o); o += 4 + 4 * nn + 4 * nn * nNode;
  const nl = I(o); o += 4 + 4 * nl + 4 * nl * nLink;
  const nSV = I(o); o += 4 + 4 * nSV; const nNV = I(o); o += 4 + 4 * nNV; const nLV = I(o); o += 4 + 4 * nLV; const nYV = I(o); o += 4 + 4 * nYV;
  const start = dv.getFloat64(o, true); o += 8; const step = I(o);
  const rec = 8 + 4 * (nSub * nSV + nNode * nNV + nLink * nLV + nYV);
  return { dv, nSub, nNode, nLink, nPoll, flowUnits, subs, nodes, links, nP, outPos, rec, nSV, nNV, nLV, nYV, start, step };
}
function stampHours(O) {
  if (!O.hours) { O.hours = new Float64Array(O.nP); for (let p = 0; p < O.nP; p++) O.hours[p] = (O.dv.getFloat64(O.outPos + p * O.rec, true) - O.start) * 24; }
  return O.hours;
}
function objSeries(O, kind, id, v) {
  if (!O || !O.nP) return null;
  const list = kind === 'node' ? O.nodes : O.links, i = list.findIndex(x => x.toUpperCase() === String(id).toUpperCase());
  if (i < 0) return null;
  const nv = kind === 'node' ? O.nNV : O.nLV; if (v >= nv) return null;
  const off = kind === 'node' ? O.nSub * O.nSV + i * O.nNV : O.nSub * O.nSV + O.nNode * O.nNV + i * O.nLV;
  const base = O.outPos + 8 + 4 * (off + v), a = new Float32Array(O.nP);
  for (let p = 0; p < O.nP; p++) a[p] = O.dv.getFloat32(base + p * O.rec, true);
  return a;
}
function readRpt(t, fu) {
  const num = s => { const x = parseFloat(s); return isFinite(x) ? x : null; };
  const r = { errs: [...t.matchAll(/^\s*ERROR (\d+):?\s*([^\n]*)/gm)].map(m => ({ code: +m[1], text: m[2].trim() })), cont: null, flood: null, peak: null, vol: null, tr: '' };
  const i = t.indexOf('Flow Routing Continuity');
  if (i >= 0) {
    const seg = t.slice(i, i + 2500);
    let m = /Continuity Error \(%\) \.+\s+(\S+)/.exec(seg); if (m) r.cont = num(m[1]);
    m = /Flooding Loss \.+\s+(\S+)/.exec(seg); if (m) { const v = num(m[1]); if (v != null) r.flood = v * (fu < 3 ? 1233.48 : 10000); }   // acre-feet or hectare-metres -> m3
  }
  const j = t.indexOf('Outfall Loading Summary');
  if (j >= 0) {
    const m = /\n\s*System\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)/.exec(t.slice(j));
    if (m) { r.peak = num(m[3]); const v = num(m[4]); if (v != null) r.vol = v * (fu < 3 ? 3785.41 : 1000); }   // 10^6 gal or 10^6 ltr -> m3
  }
  const L = t.split('\n'), keep = []; let on = 0;
  for (let k = 0; k < L.length; k++) {
    const s = L[k];
    if (/TRANSPORT routing v/.test(s)) { on = 1; if (k > 0) keep.push(L[k - 1]); }
    if (/TRANSPORT Conduit Summary|TRANSPORT Surcharge Storage Summary/.test(s)) { on = 2; if (k > 0) keep.push(L[k - 1]); }
    if (on) keep.push(s);
    if (on === 1 && /Not modelled:/.test(s)) { on = 0; keep.push(''); }
    if (on === 2 && /No junction stored surcharge/.test(s)) { on = 0; keep.push(''); }
    if (on === 2 && /^\s*$/.test(s) && keep.length > 4 && !/^\s*$/.test(keep[keep.length - 2] || '') && /^\s+\S+\s+[\d.]+/.test(keep[keep.length - 2] || '')) { on = 0; }
  }
  r.tr = keep.join('\n').replace(/\n{3,}/g, '\n\n').trim();
  return r;
}

/* ---------------------------------------------------------------- models */
function fillModels() {
  let h = '<optgroup label="Test networks, with SWMM 4.4H\'s printed hydrographs">';
  DATA.cases.forEach((c, i) => { h += `<option value="c${i}">${esc(c.id.replace(/_/g, ' '))}</option>`; });
  h += '</optgroup><optgroup label="SWMM5 models (no SWMM4 reference)">';
  DATA.models.forEach((m, i) => { h += `<option value="m${i}">${esc(m.label)}</option>`; });
  h += '</optgroup>';
  $('#modelSel').innerHTML = h;
}
function setModel(key) {
  if (key[0] === 'c') { const c = DATA.cases[+key.slice(1)]; CUR = { key, name: c.id, text: c.inp, note: c.note, caseObj: c }; }
  else if (key[0] === 'm') { const m = DATA.models[+key.slice(1)]; CUR = { key, name: m.file.replace(/\.inp$/i, ''), text: m.inp, note: m.note, caseObj: null }; }
  $('#modelNote').innerHTML = esc(CUR.note) + (CUR.caseObj ? ' <span class="tag panel">SWMM 4.4H reference</span>' : '');
  RUN = null; renderSummary(); renderTiles(); drawChart(); $('#dlRow').innerHTML = '';
}
$('#modelSel').addEventListener('change', e => { setModel(e.target.value); runAll(); });
async function loadFile(f) {
  if (!f) return;
  const text = await f.text();
  if (!/\[OPTIONS\]|\[JUNCTIONS\]|\[CONDUITS\]/i.test(text)) { toast('That does not look like a SWMM5 .inp file.'); return; }
  CUR = { key: 'file', name: f.name.replace(/\.[^.]+$/, ''), text, note: 'Your file, ' + f.name + ', ' + text.length.toLocaleString() + ' characters. Written for ' + (optionOf(text, 'FLOW_ROUTING') || 'KINWAVE') + '.', caseObj: null };
  const sel = $('#modelSel'); let o = sel.querySelector('option[value="file"]');
  if (!o) { o = document.createElement('option'); o.value = 'file'; sel.prepend(o); }
  o.textContent = 'Your file: ' + f.name; sel.value = 'file';
  $('#modelNote').textContent = CUR.note; RUN = null; runAll();
}
$('#fileIn').addEventListener('change', e => loadFile(e.target.files[0]));
const drop = $('#drop');
['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('over'); }));
drop.addEventListener('drop', e => loadFile(e.dataTransfer.files[0]));

/* ---------------------------------------------------------------- running */
async function engineModule() {
  if (!MOD) MOD = await WebAssembly.compile(b64bytes('#wasm-tr'));
  return MOD;
}
async function runText(text, opts, onP) {
  const e = new TREngine(await engineModule());
  const r = await e.run(text, Object.assign({ totalDays: durationDays(text) }, opts), onP, () => STOP);
  r.O = r.rc === 0 && !r.stopped ? readOut(r.out) : readOut(r.out);
  return r;
}
async function runAll() {
  if (BUSY || !CUR) return;
  const list = ENG.filter(e => $(e.on).checked);
  if (!list.length) { toast('Tick at least one engine.'); return; }
  BUSY = true; STOP = false; $('#runBtn').disabled = true; $('#stopBtn').disabled = false;
  const cur = CUR; RUN = { cur, res: {} };
  $('#sumTitle').textContent = 'Running ' + cur.name + '…';
  for (let k = 0; k < list.length; k++) {
    const e = list[k];
    $('#runMsg').textContent = e.name + '…';
    const text = forceRouting(cur.text, e.route);
    let r;
    try { r = await runText(text, e.opts, f => { $('#progBar').style.width = (100 * (k + f) / list.length).toFixed(1) + '%'; }); }
    catch (err) { r = { rc: -1, crashed: String(err), rpt: '', out: new Uint8Array(0), O: null, ms: 0 }; }
    r.text = text; r.fu = r.O ? r.O.flowUnits : 0; r.rep = readRpt(r.rpt || '', r.fu);
    RUN.res[e.key] = r;
    if (STOP) break;
  }
  $('#progBar').style.width = '100%';
  BUSY = false; $('#runBtn').disabled = false; $('#stopBtn').disabled = true;
  $('#runMsg').textContent = STOP ? 'Stopped.' : 'Done.';
  $('#sumTitle').textContent = cur.name + ': three methods, one engine';
  renderSummary(); fillObjects(); drawChart(); renderTiles(); downloads();
}
$('#runBtn').addEventListener('click', runAll);
$('#stopBtn').addEventListener('click', () => { STOP = true; });

function statusTag(r) {
  if (!r) return '<span class="tag panel">not run</span>';
  if (r.crashed || r.rc < 0) return '<span class="tag warn">stopped without a report</span>';
  if (r.stopped) return '<span class="tag hi">stopped</span>';
  if (r.rep.errs.length) return `<span class="tag warn">ERROR ${r.rep.errs[0].code}</span>`;
  if (r.rc) return `<span class="tag warn">code ${r.rc}</span>`;
  return '<span class="tag ok">finished</span>';
}
function renderSummary() {
  const tb = $('#sumTable tbody');
  if (!RUN) { tb.innerHTML = '<tr><td colspan="7" class="muted">Nothing run yet.</td></tr>'; $('#sumUnits').textContent = ''; return; }
  tb.innerHTML = ENG.map(e => {
    const r = RUN.res[e.key]; if (!r) return '';
    const p = r.rep, err = p.errs.length ? `<div class="faint">${esc(p.errs[0].text).slice(0, 140)}</div>` : '';
    return `<tr><td><span class="swatch" style="border-color:var(${e.color});${e.dash ? 'border-top-style:' + (e.key === 'kw' ? 'dotted' : 'dashed') : ''}"></span> <b>${e.name}</b></td><td>${statusTag(r)}${err}</td>` +
      `<td class="num">${fmt(p.cont, 2)}</td><td class="num">${p.flood == null ? '–' : fmt(volTo(p.flood), 1)}</td>` +
      `<td class="num">${p.peak == null ? '–' : fmt(flowTo(p.peak, r.fu), 3)}</td><td class="num">${p.vol == null ? '–' : fmt(volTo(p.vol), 1)}</td><td class="num">${(r.ms / 1000).toFixed(2)} s</td></tr>`;
  }).join('');
  $('#sumUnits').textContent = `Continuity: SWMM's routing continuity error, (inflow − outflow) / inflow, so negative means water made. Flooding and outfall volume in ${U.vol()}; outfall peak in ${U.flow()} (the report's System line).`;
}
function renderTiles() {
  const box = $('#trTiles');
  const r = RUN && RUN.res.tr;
  if (!r || !r.transport) { box.innerHTML = ''; $('#trBlock').textContent = r ? (r.rep.tr || 'No Transport block in this report.') : 'Run a model with TRANSPORT on.'; return; }
  const t = r.transport, pk = t[5] * Math.pow(FT, 3);
  box.innerHTML = [[fmt(t[2], 2), 'mean routing passes per conduit step'], [fmt(t[3], 3), 'largest iterated / slope-based full flow'],
    [String(t[4]), 'junctions that stored a surcharge'], [fmt(volTo(pk), 1) + ' ' + U.vol(), 'largest surcharge stored at one junction']]
    .map(([n, l]) => `<div class="tile"><div class="n">${n}</div><div class="l">${l}</div></div>`).join('');
  $('#trBlock').textContent = r.rep.tr || 'No Transport block in this report.';
}
function downloads() {
  const row = $('#dlRow'); row.innerHTML = '';
  if (!RUN) return;
  const add = (label, fn) => { const b = document.createElement('button'); b.className = 'btn ghost'; b.type = 'button'; b.textContent = label; b.addEventListener('click', fn); row.appendChild(b); };
  const nm = RUN.cur.name;
  ENG.forEach(e => { const r = RUN.res[e.key]; if (!r) return;
    add(e.name + ' .inp', () => save(`${nm}_${e.key}.inp`, new Blob([r.text], { type: 'text/plain' })));
    add(e.name + ' .rpt', () => save(`${nm}_${e.key}.rpt`, new Blob([r.rpt || ''], { type: 'text/plain' }))); });
  if (RUN.cur.caseObj) add('SWMM4 deck .dat', () => save(`${nm}_swmm44h.dat`, new Blob([RUN.cur.caseObj.dat], { type: 'text/plain' })));
}

/* ---------------------------------------------------------------- chart */
const VARS = { link: [[0, 'Flow', 'flow'], [1, 'Depth', 'len'], [2, 'Velocity', 'vel'], [4, 'Capacity (fraction full)', 'none']],
               node: [[4, 'Total inflow', 'flow'], [0, 'Depth', 'len'], [5, 'Flooding', 'flow'], [2, 'Volume', 'vol3']] };
function baseO() { if (!RUN) return null; for (const e of ENG) { const r = RUN.res[e.key]; if (r && r.O && r.O.nP) return r.O; } return null; }
function fillObjects() {
  const O = baseO(), kind = $('#kindSel').value, sel = $('#objSel');
  const ids = O ? (kind === 'node' ? O.nodes : O.links) : [];
  const keep = sel.value;
  sel.innerHTML = ids.map(id => `<option>${esc(id)}</option>`).join('');
  const pref = RUN && RUN.cur.caseObj ? (kind === 'link' ? RUN.cur.caseObj.printed[0] : RUN.cur.caseObj.outlets[0]) : null;
  if (ids.includes(keep)) sel.value = keep; else if (pref && ids.includes(pref)) sel.value = pref;
  $('#varSel').innerHTML = VARS[kind].map(([v, n]) => `<option value="${v}">${n}</option>`).join('');
}
$('#kindSel').addEventListener('change', () => { fillObjects(); drawChart(); });
$('#objSel').addEventListener('change', drawChart);
$('#varSel').addEventListener('change', drawChart);
function convSeries(s, kindU, fu) {
  if (!s) return null;
  const f = kindU === 'flow' ? x => flowTo(x, fu) : kindU === 'len' ? x => lenTo(x, fu) : kindU === 'vel' ? x => lenTo(x, fu) : kindU === 'vol3' ? x => volTo((fu < 3 ? Math.pow(FT, 3) : 1) * x) : x => x;
  return Array.from(s, f);
}
function niceTicks(lo, hi, n) { const span = hi - lo || 1, st = Math.pow(10, Math.floor(Math.log10(span / n))), e = span / n / st, step = st * (e >= 5 ? 10 : e >= 2 ? 5 : e >= 1 ? 2 : 1); const out = []; for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9 * span; v += step) out.push(+v.toFixed(10)); return out; }
function plot(svg, W, H, lines, yLabel) {
  const L = 62, Rm = 14, T = 12, B = 38, ink = cssv('--f-dim'), grid = cssv('--f-line');
  const live = lines.filter(l => l.s && l.s.length);
  if (!live.length) { svg.innerHTML = `<text x="${W / 2}" y="${H / 2}" fill="${ink}" font-size="13" text-anchor="middle">Run a model to draw its hydrographs</text>`; return; }
  let ymin = Infinity, ymax = -Infinity, tEnd = 0;
  for (const l of live) { for (const x of l.s) { if (x < ymin) ymin = x; if (x > ymax) ymax = x; } tEnd = Math.max(tEnd, l.t[l.t.length - 1] || 0); }
  ymin = Math.min(ymin, 0); if (ymax - ymin < 1e-12) ymax = ymin + 1;
  ymax += 0.05 * (ymax - ymin); tEnd = Math.max(tEnd, 1e-9);
  const X = h => L + (W - L - Rm) * h / tEnd, Y = y => T + (H - T - B) * (1 - (y - ymin) / (ymax - ymin));
  let g = '';
  for (const yv of niceTicks(ymin, ymax, 5)) g += `<line x1="${L}" x2="${W - Rm}" y1="${Y(yv).toFixed(1)}" y2="${Y(yv).toFixed(1)}" stroke="${grid}"/><text x="${L - 6}" y="${(Y(yv) + 4).toFixed(1)}" fill="${ink}" font-size="11" text-anchor="end">${+yv.toPrecision(4)}</text>`;
  for (const hv of niceTicks(0, tEnd, 6)) { if (hv > tEnd) continue; g += `<line x1="${X(hv).toFixed(1)}" x2="${X(hv).toFixed(1)}" y1="${H - B}" y2="${H - B + 4}" stroke="${grid}"/><text x="${X(hv).toFixed(1)}" y="${H - B + 16}" fill="${ink}" font-size="11" text-anchor="middle">${+hv.toPrecision(4)}</text>`; }
  g += `<text x="${(L + W - Rm) / 2}" y="${H - 5}" fill="${ink}" font-size="11" text-anchor="middle">hours</text><text x="13" y="${(T + H - B) / 2}" fill="${ink}" font-size="11" text-anchor="middle" transform="rotate(-90 13 ${(T + H - B) / 2})">${esc(yLabel)}</text>`;
  for (const l of live) {
    const n = l.s.length, stride = Math.max(1, Math.floor(n / 1600)); let d = '';
    for (let p = 0; p < n; p += stride) d += (d ? 'L' : 'M') + X(l.t[p]).toFixed(1) + ' ' + Y(l.s[p]).toFixed(1);
    if ((n - 1) % stride) d += 'L' + X(l.t[n - 1]).toFixed(1) + ' ' + Y(l.s[n - 1]).toFixed(1);
    g += `<path d="${d}" fill="none" stroke="${l.c}" stroke-width="${l.w}" ${l.op ? `opacity="${l.op}"` : ''} ${l.dash ? `stroke-dasharray="${l.dash}"` : ''} stroke-linejoin="round" stroke-linecap="round"/>`;
  }
  svg.innerHTML = g;
}
let PLOTTED = null;
function drawChart() {
  const svg = $('#chart'); if (!svg) return;
  const kind = $('#kindSel').value, id = $('#objSel').value, v = +($('#varSel').value || 0);
  const vdef = (VARS[kind].find(x => x[0] === v) || VARS[kind][0]);
  const unit = vdef[2] === 'flow' ? U.flow() : vdef[2] === 'len' ? U.len() : vdef[2] === 'vel' ? U.vel() : vdef[2] === 'vol3' ? U.vol() : '';
  const lines = [], leg = []; PLOTTED = { id, kind, name: vdef[1], unit, cols: [] };
  const c = RUN && RUN.cur.caseObj;
  if (c && id && ((kind === 'link' && v === 0) || (kind === 'node' && v === 4)) && c.s4[id]) {
    const s = c.s4[id].map(x => flowTo(x, 0)), t = s.map((_, k) => (k + 1) / 60);
    lines.push({ s, t, c: cssv('--s4'), w: 7, op: 0.28 }); leg.push(`<span><span class="swatch" style="border-color:var(--s4);border-top-width:6px;opacity:.45"></span>SWMM 4.4H, printed</span>`);
    PLOTTED.cols.push({ name: 'SWMM 4.4H printed', t, s });
  }
  if (RUN && id) for (const e of [ENG[2], ENG[1], ENG[0]]) {
    const r = RUN.res[e.key]; if (!r || !r.O || !r.O.nP) continue;
    const s = convSeries(objSeries(r.O, kind, id, v), vdef[2], r.fu); if (!s) continue;
    const t = Array.from(stampHours(r.O));
    lines.push({ s, t, c: cssv(e.color), w: e.w, dash: e.dash });
    leg.unshift(`<span><span class="swatch" style="border-color:var(${e.color});${e.dash ? 'border-top-style:' + (e.key === 'kw' ? 'dotted' : 'dashed') : ''}"></span>${e.name}</span>`);
    PLOTTED.cols.push({ name: e.name, t, s });
  }
  plot(svg, 880, 340, lines, `${vdef[1]}${unit ? ' (' + unit + ')' : ''}`);
  $('#legend').innerHTML = leg.join('');
  $('#chartTitle').textContent = id ? `${kind === 'link' ? 'Link' : 'Node'} ${id}: ${vdef[1].toLowerCase()}` : ' ';
  let note = '';
  if (c && PLOTTED.cols.length > 1 && PLOTTED.cols[0].name.startsWith('SWMM 4.4H')) {
    const tr = PLOTTED.cols.find(x => x.name === 'TRANSPORT');
    if (tr) { const m = metrics(c.s4[id], Array.from(objSeries(RUN.res.tr.O, kind, id, v))); note = `TRANSPORT against SWMM 4.4H here: NSE ${m.nse.toFixed(4)}, peak ${fmt(m.pk, 3)}%, volume ${fmt(m.vol, 3)}%.`; }
  } else if (c) note = 'SWMM 4.4H printed flows only: pick a conduit\'s Flow or the outlet node\'s Total inflow to see it.';
  $('#chartNote').textContent = note;
}
function exportCSV() {
  if (!PLOTTED || !PLOTTED.cols.length) { toast('Run a model and pick a series first.'); return; }
  const cols = PLOTTED.cols, n = Math.max(...cols.map(c => c.s.length));
  let s = `# swmm5-transport ${RUN ? RUN.cur.name : ''}, ${PLOTTED.kind} ${PLOTTED.id}, ${PLOTTED.name}${PLOTTED.unit ? ' (' + PLOTTED.unit + ')' : ''}\n` + cols.map(c => `hours_${c.name.replace(/\W+/g, '_')},${c.name}`).join(',') + '\n';
  for (let i = 0; i < n; i++) s += cols.map(c => i < c.s.length ? `${c.t[i].toFixed(5)},${(+c.s[i]).toPrecision(7)}` : ',').join(',') + '\n';
  save(`swmm5-transport_${RUN ? RUN.cur.name : 'run'}_${PLOTTED.id}.csv`, new Blob([s], { type: 'text/csv' }));
}
$('#exportBtn').addEventListener('click', () => {
  const v = $$('.view').find(x => !x.hidden).id;
  if (v === 'view-verify') return exportVerify();
  exportCSV();
});

/* ---------------------------------------------------------------- verify */
function metrics(ref, sim) {
  const n = Math.min(ref.length, sim.length); if (!n) return { nse: NaN, pk: NaN, vol: NaN };
  let pr = -Infinity, ps = -Infinity, vr = 0, vs = 0, mean = 0, sse = 0, sst = 0;
  for (let i = 0; i < n; i++) { pr = Math.max(pr, ref[i]); ps = Math.max(ps, sim[i]); vr += ref[i]; vs += sim[i]; mean += ref[i]; }
  mean /= n; for (let i = 0; i < n; i++) { sse += (ref[i] - sim[i]) ** 2; sst += (ref[i] - mean) ** 2; }
  return { nse: 1 - sse / (sst || 1e-30), pk: pr ? 100 * (ps - pr) / pr : 0, vol: vr ? 100 * (vs - vr) / vr : 0 };
}
function worst(ms) { return { nse: Math.min(...ms.map(m => m.nse)), pk: Math.max(...ms.map(m => Math.abs(m.pk !== undefined ? m.pk : m.peak_diff_pct))), vol: Math.max(...ms.map(m => Math.abs(m.vol !== undefined ? m.vol : m.vol_diff_pct))) }; }
function cell(w) { return w ? `<td class="num">${w.nse.toFixed(4)}</td><td class="num">${w.pk.toFixed(2)}</td><td class="num">${w.vol.toFixed(2)}</td>` : '<td class="num">–</td><td class="num">–</td><td class="num">–</td>'; }
function verifyTable() {
  let h = '<thead><tr><th rowspan="2">Case</th><th rowspan="2">What it tests</th><th colspan="3">TRANSPORT, native</th><th colspan="3">KINWAVE, native</th><th colspan="3">DYNWAVE, native</th><th colspan="3">TRANSPORT, this browser</th><th rowspan="2"></th></tr><tr>' +
    '<th class="num">NSE</th><th class="num">peak %</th><th class="num">vol %</th>'.repeat(4) + '</tr></thead><tbody>';
  DATA.cases.forEach((c, i) => {
    const nat = k => worst(Object.values(c.native[k]).map(m => ({ nse: m.nse, pk: m.peak_diff_pct, vol: m.vol_diff_pct })));
    const lv = LIVE[c.id];
    let tag = '';
    if (lv && lv.err) tag = `<span class="tag warn">${esc(lv.err)}</span>`;
    else if (lv) { const n = nat('transport'); tag = Math.abs(lv.w.nse - n.nse) <= 2e-4 && Math.abs(lv.w.pk - n.pk) <= 0.02 && Math.abs(lv.w.vol - n.vol) <= 0.02 ? '<span class="tag ok">same as native</span>' : '<span class="tag hi">differs from native</span>'; }
    h += `<tr><td><b>${esc(c.id.split('_')[0])}</b></td><td class="small">${esc(c.note)}</td>${cell(nat('transport'))}${cell(nat('kinwave'))}${cell(nat('dynwave'))}${cell(lv && lv.w)}<td>${tag} <button class="btn ghost small" data-open="${i}" type="button">Open</button></td></tr>`;
  });
  $('#verifyTable').innerHTML = h + '</tbody>';
  $$('#verifyTable [data-open]').forEach(b => b.addEventListener('click', () => { $('#modelSel').value = 'c' + b.dataset.open; setModel('c' + b.dataset.open); showView('run'); runAll(); }));
}
async function verifyAll() {
  if (BUSY) return; BUSY = true; $('#verifyBtn').disabled = true; STOP = false;
  let same = 0;
  for (const c of DATA.cases) {
    $('#verifyMsg').textContent = 'Routing ' + c.id + '…';
    try {
      const r = await runText(c.inp, {}, () => {});
      const ms = c.printed.map(e => { const isLink = r.O.links.includes(e); const s = objSeries(r.O, isLink ? 'link' : 'node', e, isLink ? 0 : 4); return metrics(c.s4[e], Array.from(s)); });
      LIVE[c.id] = { w: worst(ms) };
    } catch (err) { LIVE[c.id] = { err: 'failed: ' + err }; }
    verifyTable();
  }
  same = $$('#verifyTable .tag.ok').length;
  $('#verifyMsg').textContent = `${same} of ${DATA.cases.length} cases scored here exactly as natively.`;
  BUSY = false; $('#verifyBtn').disabled = false;
}
$('#verifyBtn').addEventListener('click', verifyAll);
function exportVerify() {
  let s = 'case,engine,run,nse_worst,peak_pct_worst,vol_pct_worst\n';
  DATA.cases.forEach(c => {
    for (const k of ['transport', 'kinwave', 'dynwave']) { const w = worst(Object.values(c.native[k]).map(m => ({ nse: m.nse, pk: m.peak_diff_pct, vol: m.vol_diff_pct }))); s += `${c.id},${k},native,${w.nse},${w.pk},${w.vol}\n`; }
    if (LIVE[c.id] && LIVE[c.id].w) { const w = LIVE[c.id].w; s += `${c.id},transport,browser,${w.nse.toFixed(6)},${w.pk.toFixed(4)},${w.vol.toFixed(4)}\n`; }
  });
  save('swmm5-transport_verify.csv', new Blob([s], { type: 'text/csv' }));
}
function staticTiles() {
  const tile = (n, l) => `<div class="tile"><div class="n">${n}</div><div class="l">${l}</div></div>`;
  $('#nullTiles').innerHTML = tile(`${DATA.null.runs - DATA.null.differ} of ${DATA.null.runs}`, 'runs with identical .out and .rpt') + tile(String(DATA.null.files), 'networks, four KW/SF settings');
  $('#wasmTiles').innerHTML = tile(`${DATA.wasm_parity.same} of ${DATA.wasm_parity.runs}`, 'runs with identical .out bytes') + tile('<span id="shaOk">…</span>', 'engine bytes match the published build');
  const C = DATA.corpus;
  $('#corpTiles').innerHTML = tile(C.models.toLocaleString(), 'DYNWAVE models') + tile(C.tr_finished.toLocaleString(), 'finish under TRANSPORT') + tile(C.kw_finished.toLocaleString(), 'finish under KINWAVE + KW/SF') + tile(C.compared.toLocaleString(), 'all three finished, flow to an outfall');
  $('#corpFig').innerHTML = FIGS['fig-corpus'].app; $('#corpCap').textContent = FIGS['fig-corpus'].caption;
  const codes = [...new Set([...Object.keys(C.tr_errors), ...Object.keys(C.kw_errors), ...Object.keys(C.dw_errors)])];
  $('#corpStops').innerHTML = '<thead><tr><th>Stop</th><th class="num">DYNWAVE</th><th class="num">KINWAVE</th><th class="num">TRANSPORT</th></tr></thead><tbody>' +
    codes.map(k => `<tr><td>${/^-/.test(k) ? 'code ' + k : k === 'timeout' ? 'time cap' : 'ERROR ' + k}</td><td class="num">${C.dw_errors[k] || 0}</td><td class="num">${C.kw_errors[k] || 0}</td><td class="num">${C.tr_errors[k] || 0}</td></tr>`).join('') + '</tbody>';
  const bandRow = (lab, o) => `<tr><td>${lab}</td>` + ['<=1%', '<=5%', '<=10%', '<=25%', '>25%'].map(b => `<td class="num">${o[b] || 0}</td>`).join('') + '</tr>';
  $('#corpBands').innerHTML = '<thead><tr><th>Of the ' + C.compared + ' models where all three finished</th><th class="num">≤ 1%</th><th class="num">1 to 5%</th><th class="num">5 to 10%</th><th class="num">10 to 25%</th><th class="num">&gt; 25%</th></tr></thead><tbody>' +
    bandRow('Routing continuity, DYNWAVE', C.dw_continuity) + bandRow('Routing continuity, KINWAVE', C.kw_continuity) + bandRow('Routing continuity, TRANSPORT', C.tr_continuity) +
    bandRow('Outfall peak against DYNWAVE, KINWAVE', C.kw_vs_dw_outfall_peak) + bandRow('Outfall peak against DYNWAVE, TRANSPORT', C.tr_vs_dw_outfall_peak) +
    bandRow('Outfall volume against DYNWAVE, KINWAVE', C.kw_vs_dw_outfall_volume) + bandRow('Outfall volume against DYNWAVE, TRANSPORT', C.tr_vs_dw_outfall_volume) + '</tbody>';
}
async function aboutEngine() {
  const u = b64bytes('#wasm-tr'), h = await sha256(u);
  const ok = h && h === WASM_SHA;
  $('#aboutEngine').innerHTML = `<tbody><tr><td>File</td><td><code>swmm524tr.wasm</code>, ${u.length.toLocaleString()} bytes</td></tr><tr><td>SHA-256</td><td><code style="word-break:break-all">${esc(h || 'not available in this browser')}</code> ${ok ? '<span class="tag ok">matches wasm/ in the repository</span>' : h ? '<span class="tag warn">differs</span>' : ''}</td></tr>` +
    `<tr><td>Built from</td><td>swmm5-transport v0.1 source (EPA 5.2.4 + KW/SF v1.3.1 + tranrout.c), clang 18 for wasm32-wasi</td></tr><tr><td>Exports</td><td><code>swmm_setTransport</code>, <code>swmm_getTransportStats</code>, the KW/SF calls and the usual SWMM API</td></tr></tbody>`;
  const s = $('#shaOk'); if (s) s.textContent = ok ? 'yes' : h ? 'no' : 'n/a';
}

/* ---------------------------------------------------------------- doc */
function buildToc() {
  const hs = $$('#essay h2'); $('#toc').innerHTML = hs.map((h, i) => { h.id = h.id || 'sec' + i; return `<a href="#${h.id}">${esc(h.textContent)}</a>`; }).join('');
  $$('#toc a').forEach(a => a.addEventListener('click', e => { e.preventDefault(); const t = document.getElementById(a.getAttribute('href').slice(1)); if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' }); }));
}

/* ---------------------------------------------------------------- help, tour, GIF */
function openWelcome() { $('#welcome').hidden = false; $('#welcomeClose').focus(); }
function closeWelcome() { $('#welcome').hidden = true; try { localStorage.setItem('swmm5tr_seen', '1'); } catch (e) {} }
$('#helpBtn').addEventListener('click', openWelcome);
$('#welcomeClose').addEventListener('click', closeWelcome);
$('#welcomeTour').addEventListener('click', () => { closeWelcome(); startTour(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') { $('#welcome').hidden = true; endTour(); } });
const TOUR = [
  ['#modelSel', 'Pick a model', 'Eleven test networks carry SWMM 4.4H\'s printed hydrographs. The SWMM5 models and your own .inp run without a SWMM4 reference.'],
  ['#engines', 'Choose the engines', 'One WebAssembly build runs all three. The page rewrites the FLOW_ROUTING line for each run.'],
  ['#runBtn', 'Run', 'The three runs happen here, in your browser, in small slices so the page stays live. Stop ends a long run.'],
  ['#sumTable', 'Read the summary', 'Continuity, flooding, outfall peak and volume and run time, one row per method. Units follow the SI/US switch.'],
  ['#chartBox', 'Compare the hydrographs', 'Pick any link or node. For a test network the wide band is SWMM 4.4H\'s printed output and TRANSPORT should lie on it.'],
  ['#tabVerify', 'Check it yourself', 'Verify routes all eleven networks again in this browser and scores them against SWMM 4.4H.'],
  ['#helpBtn', 'Help any time', 'The ? button brings back the welcome. The Doc tab explains how Transport works, with the numbers.']];
let TI = -1;
function placeTour() {
  const [sel, h, p] = TOUR[TI], el = $(sel); if (!el) return endTour();
  el.scrollIntoView({ block: 'center' });
  setTimeout(() => {
    const r = el.getBoundingClientRect(), hl = $('#tourHL'), tip = $('#tourTip');
    Object.assign(hl.style, { left: (r.left - 6) + 'px', top: (r.top - 6) + 'px', width: (r.width + 12) + 'px', height: (r.height + 12) + 'px' }); hl.hidden = false;
    $('#tourT').textContent = h; $('#tourP').textContent = p; $('#tourN').textContent = `${TI + 1} of ${TOUR.length}`;
    $('#tourNext').textContent = TI === TOUR.length - 1 ? 'Done' : 'Next'; tip.hidden = false;
    const tw = Math.min(340, innerWidth - 24), below = r.bottom + 14 + 170 < innerHeight;
    tip.style.left = Math.max(12, Math.min(innerWidth - tw - 12, r.left)) + 'px'; tip.style.width = tw + 'px';
    tip.style.top = (below ? r.bottom + 14 : Math.max(12, r.top - 14 - tip.offsetHeight)) + 'px';
  }, 120);
}
function startTour() { showView('run'); TI = 0; placeTour(); }
function endTour() { TI = -1; $('#tourHL').hidden = true; $('#tourTip').hidden = true; }
$('#tourBtn').addEventListener('click', startTour);
$('#tourNext').addEventListener('click', () => { if (TI >= TOUR.length - 1) return endTour(); TI++; if (TOUR[TI][0] === '#tabVerify') showView('run'); placeTour(); });
$('#tourEnd').addEventListener('click', endTour);
addEventListener('resize', () => { if (TI >= 0) placeTour(); });

let REC = null;
function loadScript(src) { return new Promise((res, rej) => { const s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = rej; document.head.appendChild(s); }); }
$('#gifBtn').addEventListener('click', async () => {
  if (REC) { REC.stop = true; return; }
  try { if (!window.html2canvas) await loadScript('https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js'); }
  catch (e) { toast('The capture library could not load.'); return; }
  REC = { frames: [], stop: false }; $('#gifBtn').textContent = 'Recording… click to stop';
  if (!RUN && !BUSY) { showView('run'); await runAll(); }
  const steps = [['run', 'Run: one model as TRANSPORT, KINWAVE and DYNWAVE, with SWMM 4.4H printed'], ['verify', 'Verify: eleven networks scored against SWMM 4.4H'], ['corpus', 'Corpus: 3,218 dynamic-wave models forced to TRANSPORT'], ['doc', 'Doc: how a Transport conduit step works']];
  const bg = getComputedStyle(document.body).backgroundColor, capbar = cssv('--capbar'), capink = cssv('--capink');
  for (const [v, cap] of steps) {
    if (REC.stop) break; showView(v); scrollTo(0, 0); await new Promise(r => setTimeout(r, 400));
    for (let k = 0; k < 4 && !REC.stop; k++) {
      const c = await html2canvas($('#app'), { backgroundColor: bg, scale: 0.6, logging: false, height: Math.min($('#app').scrollHeight, 900), windowHeight: 900 });
      const ctx = c.getContext('2d'); ctx.fillStyle = capbar; ctx.fillRect(0, c.height - 30, c.width, 30);
      ctx.fillStyle = capink; ctx.font = '15px sans-serif'; ctx.fillText(cap, 12, c.height - 10);
      REC.frames.push(c); await new Promise(r => setTimeout(r, 350));
    }
  }
  const frames = REC.frames; REC = null; $('#gifBtn').textContent = 'Make a GIF'; showView('run'); if (!frames.length) return;
  let blob = null, ext = 'gif';
  try {
    if (!window.GIF) await loadScript('https://cdnjs.cloudflare.com/ajax/libs/gif.js/0.2.0/gif.js');
    const wurl = URL.createObjectURL(new Blob(["importScripts('https://cdnjs.cloudflare.com/ajax/libs/gif.js/0.2.0/gif.worker.js');"], { type: 'text/javascript' }));
    blob = await new Promise((res, rej) => { const g = new GIF({ workers: 2, quality: 12, workerScript: wurl, width: frames[0].width, height: frames[0].height }); frames.forEach(f => g.addFrame(f, { delay: 700 })); g.on('finished', res); g.on('abort', () => rej(new Error('aborted'))); setTimeout(() => rej(new Error('timeout')), 60000); g.render(); });
  } catch (e) {
    try {
      ext = 'webm'; const cv = document.createElement('canvas'); cv.width = frames[0].width; cv.height = frames[0].height;
      const cx = cv.getContext('2d'), str = cv.captureStream(4), mr = new MediaRecorder(str, { mimeType: 'video/webm' }), ch = [];
      mr.ondataavailable = ev => ch.push(ev.data);
      blob = await new Promise(res => { mr.onstop = () => res(new Blob(ch, { type: 'video/webm' })); mr.start(); let i = 0; const nx = () => { if (i >= frames.length) return mr.stop(); cx.drawImage(frames[i++], 0, 0); setTimeout(nx, 700); }; nx(); });
    } catch (e2) { toast('This browser cannot encode the recording.'); return; }
  }
  save('swmm5-transport-walkthrough.' + ext, blob);
});

/* ---------------------------------------------------------------- boot */
(function boot() {
  let pref = 'dark'; try { pref = localStorage.getItem('swmm5tr_theme') || 'dark'; } catch (e) {}
  applyTheme(pref);
  fillModels(); verifyTable(); staticTiles(); buildToc(); aboutEngine();
  const start = DATA.cases.findIndex(c => c.id === 'c3_chain_surcharge');
  $('#modelSel').value = 'c' + start; setModel('c' + start);
  let seen = false; try { seen = localStorage.getItem('swmm5tr_seen') === '1'; } catch (e) {}
  if (!seen) openWelcome();
  runAll();
})();
