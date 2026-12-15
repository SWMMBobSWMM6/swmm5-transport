/* ---------------------------------------------------------------- Results tab
   Every file the three engines wrote, a graph for any node, link, subcatchment or the
   system, and swmm5-kw compared with stock EPA 5.2.4 and the dynamic-wave reference,
   object by object. Everything is read from the runs' own .out and .rpt bytes. */
const RKEYS = ['stock', 'kw', 'dw'];
const RNAME = { stock: 'Stock 5.2.4, same routing', kw: 'swmm5-kw', dw: 'Stock 5.2.4, dynamic wave' };
const RSTYLE = { stock: ['--epa', '2 4', 1.7], kw: ['--kw', '', 2.2], dw: ['--dw', '7 5', 1.7] };
const RES = { kind: 'link', v: 0, sel: null, page: 0, rows: null, rowsKey: '', rptKey: 'kw', busy: 0 };
const GAL_PER_PAGE = 24;

function resBase() { const R = RUN; return R && ((R.kw && R.kw.O && R.kw.O.nP ? R.kw.O : null) || (R.stock && R.stock.O && R.stock.O.nP ? R.stock.O : null) || (R.dw && R.dw.O && R.dw.O.nP ? R.dw.O : null)); }
function usUnits(O) { return O.flowUnits < 3; }
function varNames(O, kind) {
  const us = usUnits(O), F = UNITS[O.flowUnits], L = us ? 'ft' : 'm', V = us ? 'ft³' : 'm³', I = us ? 'in/hr' : 'mm/hr', D = us ? 'in' : 'mm', Dd = us ? 'in/day' : 'mm/day';
  const pol = O.polls.map((p, i) => `${p} (${['mg/L', 'µg/L', 'counts/L'][O.pollUnits[i]] || 'conc.'})`);
  let a, n;
  if (kind === 'sub') { a = [`Rainfall (${I})`, `Snow depth (${D})`, `Evaporation loss (${Dd})`, `Infiltration loss (${I})`, `Runoff (${F})`, `Groundwater flow (${F})`, `Groundwater elevation (${L})`, 'Soil moisture (fraction)', ...pol.map(p => 'Washoff ' + p)]; n = O.nSV; }
  else if (kind === 'node') { a = [`Depth (${L})`, `Head (${L})`, `Volume (${V})`, `Lateral inflow (${F})`, `Total inflow (${F})`, `Flooding (${F})`, ...pol]; n = O.nNV; }
  else if (kind === 'link') { a = [`Flow (${F})`, `Depth (${L})`, `Velocity (${us ? 'ft/s' : 'm/s'})`, `Volume (${V})`, 'Capacity (fraction full)', ...pol]; n = O.nLV; }
  else { a = [`Air temperature (${us ? '°F' : '°C'})`, `Rainfall (${I})`, `Snow depth (${D})`, `Evaporation and infiltration (${I})`, `Runoff (${F})`, `Dry-weather inflow (${F})`, `Groundwater inflow (${F})`, `RDII inflow (${F})`, `Direct inflow (${F})`, `Total lateral inflow (${F})`, `Flooding (${F})`, `Outflow (${F})`, `Storage volume (${V})`, `Evaporation rate (${Dd})`, `Potential evapotranspiration (${Dd})`]; n = O.nYV; }
  const out = a.slice(0, n); for (let i = out.length; i < n; i++) out.push('Variable ' + (i + 1));
  return out;
}
function objIds(O, kind) { return kind === 'sub' ? O.subs : kind === 'node' ? O.nodes : kind === 'link' ? O.links : ['System']; }
function objIndex(O, kind, id) {
  if (kind === 'sys') return 0;
  O.ix = O.ix || {};
  if (!O.ix[kind]) O.ix[kind] = new Map(objIds(O, kind).map((x, i) => [x.toUpperCase(), i]));
  const i = O.ix[kind].get(String(id).toUpperCase()); return i == null ? -1 : i;
}
function objSeries(O, kind, i, v) {
  if (!O || !O.nP || i < 0) return null;
  const nv = kind === 'sub' ? O.nSV : kind === 'node' ? O.nNV : kind === 'link' ? O.nLV : O.nYV; if (v >= nv) return null;
  const off = kind === 'sub' ? i * O.nSV : kind === 'node' ? O.nSub * O.nSV + i * O.nNV : kind === 'link' ? O.nSub * O.nSV + O.nNode * O.nNV + i * O.nLV : O.nSub * O.nSV + O.nNode * O.nNV + O.nLink * O.nLV;
  const base = O.outPos + 8 + 4 * (off + v), a = new Float32Array(O.nP);
  for (let p = 0; p < O.nP; p++) a[p] = O.dv.getFloat32(base + p * O.rec, true);
  return a;
}
function runSeries(key, kind, id, v) { const r = RUN && RUN[key]; if (!r || !r.O || !r.O.nP) return null; return objSeries(r.O, kind, objIndex(r.O, kind, id), v); }
function peakOf(s, t) {
  if (!s || !s.length) return null;
  let max = -Infinity, min = Infinity, imax = 0, imin = 0, sum = 0;
  for (let p = 0; p < s.length; p++) { const x = s[p]; sum += x; if (x > max) { max = x; imax = p; } if (x < min) { min = x; imin = p; } }
  const useMin = Math.abs(min) > Math.abs(max);
  return { peak: useMin ? min : max, at: t[useMin ? imin : imax], max, min, mean: sum / s.length };
}
function gapOf(a, b) {
  if (!a || !b) return null;
  const n = Math.min(a.length, b.length); let g = 0, at = 0, same = a.length === b.length;
  const ua = new Uint32Array(a.buffer), ub = new Uint32Array(b.buffer);
  for (let p = 0; p < n; p++) { const d = Math.abs(a[p] - b[p]); if (d > g) { g = d; at = p; } if (same && ua[p] !== ub[p]) same = false; }
  return { gap: g, at, same };
}

/* ---- one pass over every object for the chosen variable, in slices so the page stays live */
async function computeRows(kind, v) {
  const key = `${kind}:${v}:${RUN.meta.at.getTime()}`;
  if (RES.rows && RES.rowsKey === key) return RES.rows;
  const O = resBase(), ids = objIds(O, kind), rows = [], token = ++RES.busy;
  const tk = RUN.kw && RUN.kw.O && RUN.kw.O.nP ? stampHours(RUN.kw.O) : null, ts = RUN.stock && RUN.stock.O && RUN.stock.O.nP ? stampHours(RUN.stock.O) : null, td = RUN.dw && RUN.dw.O && RUN.dw.O.nP ? stampHours(RUN.dw.O) : null;
  for (let i = 0; i < ids.length; i++) {
    const id = ids[i], k = runSeries('kw', kind, id, v), s = runSeries('stock', kind, id, v), d = runSeries('dw', kind, id, v);
    rows.push({ id, i, pk: peakOf(k, tk), ps: peakOf(s, ts), pd: peakOf(d, td), ks: gapOf(k, s), kd: gapOf(k, d) });
    if (i % 300 === 299) { $('#objNote').textContent = `Comparing ${(i + 1).toLocaleString()} of ${ids.length.toLocaleString()}…`; await new Promise(r => setTimeout(r, 0)); if (token !== RES.busy) return null; }
  }
  RES.rows = rows; RES.rowsKey = key; return rows;
}
function relGap(g, p) { if (!g) return null; const ref = Math.max(Math.abs(p && p.peak || 0), 1e-9); return g.gap / ref; }
function sortedRows() {
  const rows = (RES.rows || []).slice(), by = $('#sortSel').value;
  const num = x => x == null ? -1 : x;
  if (by === 'ks') rows.sort((a, b) => num(b.ks && b.ks.gap) - num(a.ks && a.ks.gap) || a.i - b.i);
  else if (by === 'kd') rows.sort((a, b) => num(b.kd && b.kd.gap) - num(a.kd && a.kd.gap) || a.i - b.i);
  else if (by === 'peak') rows.sort((a, b) => num(b.pk && Math.abs(b.pk.peak)) - num(a.pk && Math.abs(a.pk.peak)) || a.i - b.i);
  else if (by === 'id') rows.sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }));
  return rows;
}
function filteredRows() { const f = $('#objFind').value.trim().toUpperCase(); const r = sortedRows(); return f ? r.filter(x => x.id.toUpperCase().includes(f)) : r; }

/* ---- the page */
function renderResults() {
  const R = RUN, has = !!R;
  $('#resEmpty').classList.toggle('hidden', has); $('#resBody').classList.toggle('hidden', !has);
  if (!has) return;
  RES.rows = null; RES.rowsKey = ''; RES.page = 0;
  fileTable(); reportsView();
  const O = resBase();
  const cmpOk = !R.stopped && O;
  ['#kindSeg', '#varSel', '#sortSel', '#objFind', '#objSel'].forEach(s => { $(s).disabled = !cmpOk; });
  if (!cmpOk) {
    $('#objSel').innerHTML = ''; $('#gallery').innerHTML = ''; $('#cmpTable').innerHTML = ''; $('#cmpTiles').innerHTML = '';
    $('#resChart').innerHTML = ''; $('#resDiff').innerHTML = ''; $('#gStats').innerHTML = '';
    $('#gTitle').textContent = R.stopped ? 'A stopped run is not a result' : 'No engine wrote any results';
    $('#objNote').textContent = R.stopped ? 'Run again and let it finish to compare objects.' : 'Every run ended on an input error; the reports below say why.';
    return;
  }
  if (RES.kind === 'sys' && !O.nYV) RES.kind = 'link';
  if (RES.kind === 'link' && !O.nLink) RES.kind = O.nNode ? 'node' : 'sys';
  $$('#kindSeg button').forEach(b => { const k = b.dataset.k, n = k === 'sub' ? O.nSub : k === 'node' ? O.nNode : k === 'link' ? O.nLink : 1; b.disabled = !n; b.classList.toggle('on', k === RES.kind); b.textContent = (k === 'sub' ? 'Subcatchments' : k === 'node' ? 'Nodes' : k === 'link' ? 'Links' : 'System') + (k === 'sys' ? '' : ` (${n.toLocaleString()})`); });
  // the useful default order: against stock when stock ran and something differs, else against dynamic wave
  const sOk = R.stock && R.stock.O && R.stock.O.nP, same = sOk && R.kw && R.stock.sha && R.stock.sha === R.kw.sha;
  $('#sortSel').value = sOk && !same ? 'ks' : (R.dw && R.dw.O && R.dw.O.nP ? 'kd' : 'peak');
  fillVars(); refreshObjects(true);
}
function fillVars() {
  const O = resBase(), names = varNames(O, RES.kind);
  if (RES.v >= names.length) RES.v = 0;
  $('#varSel').innerHTML = names.map((n, i) => `<option value="${i}" ${i === RES.v ? 'selected' : ''}>${esc(n)}</option>`).join('');
}
async function refreshObjects(pickFirst) {
  const O = resBase(); $('#objNote').textContent = 'Comparing…';
  const rows = await computeRows(RES.kind, RES.v); if (!rows) return;
  const list = filteredRows();
  if (pickFirst || !RES.sel || !rows.some(r => r.id === RES.sel)) RES.sel = list.length ? list[0].id : null;
  const show = list.slice(0, 2000);
  $('#objSel').innerHTML = show.map(r => { const g = r.ks ? (r.ks.same ? 'same bytes' : 'gap ' + fmt(r.ks.gap, 3)) : r.kd ? 'gap to DW ' + fmt(r.kd.gap, 3) : ''; return `<option value="${esc(r.id)}" ${r.id === RES.sel ? 'selected' : ''}>${esc(r.id)}${g ? '  ·  ' + g : ''}</option>`; }).join('');
  const nS = rows.filter(r => r.ks && r.ks.same).length, nD = rows.filter(r => r.ks && !r.ks.same).length;
  $('#objNote').textContent = `${rows.length.toLocaleString()} ${RES.kind === 'sub' ? 'subcatchments' : RES.kind === 'node' ? 'nodes' : RES.kind === 'link' ? 'links' : 'series'}` + (RUN.stock && RUN.stock.O && RUN.stock.O.nP ? `: ${nS.toLocaleString()} with the same bytes as stock, ${nD.toLocaleString()} different` : ': stock wrote no results to compare with') + (list.length > 2000 ? `; the list shows the first 2,000 (find narrows it)` : '') + '.';
  drawResChart(); gallery(); cmpTable();
}
$$('#kindSeg button').forEach(b => b.addEventListener('click', () => { if (b.disabled || !RUN) return; RES.kind = b.dataset.k; RES.v = 0; RES.page = 0; $$('#kindSeg button').forEach(x => x.classList.toggle('on', x === b)); fillVars(); refreshObjects(true); }));
$('#varSel').addEventListener('change', () => { RES.v = +$('#varSel').value; RES.page = 0; refreshObjects(false); });
$('#sortSel').addEventListener('change', () => { RES.page = 0; refreshObjects(true); });
$('#objFind').addEventListener('input', () => { RES.page = 0; refreshObjects(false); });
$('#objSel').addEventListener('change', () => { RES.sel = $('#objSel').value; drawResChart(); });
$('#cmpDiffOnly').addEventListener('change', cmpTable);
$('#galPrev').addEventListener('click', () => { if (RES.page > 0) { RES.page--; gallery(); } });
$('#galNext').addEventListener('click', () => { const n = filteredRows().length; if ((RES.page + 1) * GAL_PER_PAGE < n) { RES.page++; gallery(); } });

/* ---- charts */
function niceTicks(lo, hi, n) { const span = hi - lo || 1, st = Math.pow(10, Math.floor(Math.log10(span / n))), e = span / n / st, step = st * (e >= 5 ? 10 : e >= 2 ? 5 : e >= 1 ? 2 : 1); const out = []; for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9 * span; v += step) out.push(+v.toFixed(10)); return out; }
function plot(svg, W, H, lines, yLabel, zeroLine) {
  const L = 62, Rm = 14, T = 12, B = 38, ink = cssv('--f-dim'), grid = cssv('--f-line');
  const live = lines.filter(l => l.s && l.s.length);
  if (!live.length) { svg.innerHTML = `<text x="${W / 2}" y="${H / 2}" fill="${ink}" font-size="13" text-anchor="middle">No run wrote this series</text>`; return null; }
  let ymin = Infinity, ymax = -Infinity, tEnd = 0;
  for (const l of live) { for (const x of l.s) { if (x < ymin) ymin = x; if (x > ymax) ymax = x; } tEnd = Math.max(tEnd, l.t[l.t.length - 1] || 0); }
  if (zeroLine) { ymin = Math.min(ymin, 0); ymax = Math.max(ymax, 0); }
  if (ymax - ymin < 1e-12) { ymax += 1; ymin -= ymin === 0 ? 0 : 1; }
  const pad = 0.04 * (ymax - ymin); ymax += pad; if (ymin < 0 || zeroLine) ymin -= pad; else ymin = Math.max(0, ymin - pad);
  tEnd = Math.max(tEnd, 1e-9);
  const X = h => L + (W - L - Rm) * h / tEnd, Y = y => T + (H - T - B) * (1 - (y - ymin) / (ymax - ymin));
  let g = '';
  for (const yv of niceTicks(ymin, ymax, 5)) g += `<line x1="${L}" x2="${W - Rm}" y1="${Y(yv).toFixed(1)}" y2="${Y(yv).toFixed(1)}" stroke="${grid}" stroke-width="1"/><text x="${L - 6}" y="${(Y(yv) + 4).toFixed(1)}" fill="${ink}" font-size="11" text-anchor="end">${+yv.toPrecision(4)}</text>`;
  for (const hv of niceTicks(0, tEnd, 6)) { if (hv > tEnd) continue; g += `<line x1="${X(hv).toFixed(1)}" x2="${X(hv).toFixed(1)}" y1="${H - B}" y2="${H - B + 4}" stroke="${grid}"/><text x="${X(hv).toFixed(1)}" y="${H - B + 16}" fill="${ink}" font-size="11" text-anchor="middle">${+hv.toPrecision(4)}</text>`; }
  if (zeroLine && ymin < 0 && ymax > 0) g += `<line x1="${L}" x2="${W - Rm}" y1="${Y(0).toFixed(1)}" y2="${Y(0).toFixed(1)}" stroke="${ink}" stroke-width="1"/>`;
  g += `<text x="${(L + W - Rm) / 2}" y="${H - 6}" fill="${ink}" font-size="11" text-anchor="middle">hours after the report start</text><text x="13" y="${(T + H - B) / 2}" fill="${ink}" font-size="11" text-anchor="middle" transform="rotate(-90 13 ${(T + H - B) / 2})">${esc(yLabel)}</text>`;
  for (const l of live) {
    const n = l.s.length, stride = Math.max(1, Math.floor(n / 1600)); let d = '';
    for (let p = 0; p < n; p += stride) d += (d ? 'L' : 'M') + X(l.t[p]).toFixed(1) + ' ' + Y(l.s[p]).toFixed(1);
    if ((n - 1) % stride) d += 'L' + X(l.t[n - 1]).toFixed(1) + ' ' + Y(l.s[n - 1]).toFixed(1);
    g += `<path d="${d}" fill="none" stroke="${l.c}" stroke-width="${l.w}" ${l.dash ? `stroke-dasharray="${l.dash}"` : ''} stroke-linejoin="round"/>`;
  }
  g += `<line id="${svg.id}-x" x1="0" x2="0" y1="${T}" y2="${H - B}" stroke="${ink}" stroke-width="1" visibility="hidden"/>`;
  svg.innerHTML = g;
  return { X, tEnd, L, Rm, W };
}
function drawResChart() {
  const R = RUN, O = resBase(); if (!R || !O || !RES.sel) { $('#resChart').innerHTML = ''; $('#resDiff').innerHTML = ''; return; }
  const names = varNames(O, RES.kind), vn = names[RES.v] || '', id = RES.sel;
  const lines = RKEYS.filter(k => R[k] && R[k].O && R[k].O.nP).map(k => ({ k, s: runSeries(k, RES.kind, id, RES.v), t: stampHours(R[k].O), c: cssv(RSTYLE[k][0]), dash: RSTYLE[k][1], w: RSTYLE[k][2] }));
  $('#gKicker').textContent = (RES.kind === 'sub' ? 'Subcatchment' : RES.kind === 'node' ? 'Node' : RES.kind === 'link' ? 'Link' : 'System') + ' · ' + vn;
  $('#gTitle').textContent = RES.kind === 'sys' ? vn : `${id}: ${vn.replace(/ \(.*\)$/, '').toLowerCase()}`;
  const geo = plot($('#resChart'), 760, 320, lines, vn, false);
  $('#resLegend').innerHTML = lines.filter(l => l.s).map(l => `<span><svg width="28" height="8"><line x1="0" x2="28" y1="4" y2="4" stroke="${l.c}" stroke-width="3" ${l.dash ? `stroke-dasharray="${l.dash}"` : ''}/></svg>${RNAME[l.k]}</span>`).join('') +
    RKEYS.filter(k => !(R[k] && R[k].O && R[k].O.nP)).map(k => `<span class="faint">${RNAME[k]}: ${R[k] ? (R[k].R.errs.length ? 'ERROR ' + [...new Set(R[k].R.errs.map(e => e.code))].join(', ') : 'no results') : 'not run'}</span>`).join('');
  // differences
  const by = Object.fromEntries(lines.map(l => [l.k, l]));
  const diff = [];
  if (by.kw && by.kw.s && by.stock && by.stock.s) { const n = Math.min(by.kw.s.length, by.stock.s.length), s = new Float32Array(n); for (let p = 0; p < n; p++) s[p] = by.kw.s[p] - by.stock.s[p]; diff.push({ k: 'ks', s, t: by.kw.t, c: cssv('--epa'), dash: '', w: 1.8, label: 'swmm5-kw minus stock 5.2.4, same routing' }); }
  if (by.kw && by.kw.s && by.dw && by.dw.s) { const n = Math.min(by.kw.s.length, by.dw.s.length), s = new Float32Array(n); for (let p = 0; p < n; p++) s[p] = by.kw.s[p] - by.dw.s[p]; diff.push({ k: 'kd', s, t: by.kw.t, c: cssv('--dw'), dash: '', w: 1.8, label: 'swmm5-kw minus stock 5.2.4, dynamic wave' }); }
  if (diff.length) plot($('#resDiff'), 760, 200, diff, 'difference', true);
  else $('#resDiff').innerHTML = `<text x="380" y="100" fill="${cssv('--f-dim')}" font-size="13" text-anchor="middle">Needs swmm5-kw and at least one other run with results</text>`;
  $('#resDiffLegend').innerHTML = diff.map(d => { const g = d.s.reduce((m, x) => Math.max(m, Math.abs(x)), 0); return `<span><svg width="28" height="8"><line x1="0" x2="28" y1="4" y2="4" stroke="${d.c}" stroke-width="3"/></svg>${d.label}: largest gap ${fmt(g, 4)}</span>`; }).join('');
  // per-run statistics
  const st = lines.filter(l => l.s).map(l => [l.k, peakOf(l.s, l.t)]);
  $('#gStats').innerHTML = `<thead><tr><th>Run</th><th class="num">Peak</th><th class="num">at hour</th><th class="num">Maximum</th><th class="num">Minimum</th><th class="num">Mean</th></tr></thead><tbody>` +
    st.map(([k, p]) => `<tr><td><span class="dot" style="display:inline-block;background:${cssv(RSTYLE[k][0])};margin-right:6px"></span>${RNAME[k]}</td><td class="num">${fmt(p.peak, 4)}</td><td class="num">${fmt(p.at, 3)}</td><td class="num">${fmt(p.max, 4)}</td><td class="num">${fmt(p.min, 4)}</td><td class="num">${fmt(p.mean, 4)}</td></tr>`).join('') + '</tbody>';
  // hover readout
  const svg = $('#resChart'), tip = $('#resTip');
  svg.onmousemove = ev => {
    if (!geo) return; const rc = svg.getBoundingClientRect(), x = (ev.clientX - rc.left) * 760 / rc.width;
    const h = (x - geo.L) / (geo.W - geo.L - geo.Rm) * geo.tEnd; if (h < 0 || h > geo.tEnd) { tip.style.display = 'none'; return; }
    const ref = lines.find(l => l.s); let p = 0, best = Infinity; for (let i = 0; i < ref.t.length; i++) { const d = Math.abs(ref.t[i] - h); if (d < best) { best = d; p = i; } }
    const xl = svg.querySelector('#resChart-x'); if (xl) { xl.setAttribute('x1', geo.X(ref.t[p])); xl.setAttribute('x2', geo.X(ref.t[p])); xl.setAttribute('visibility', 'visible'); }
    tip.innerHTML = `<b>hour ${fmt(ref.t[p], 3)}</b><br>` + lines.filter(l => l.s).map(l => `${RNAME[l.k]}: ${fmt(l.s[p], 4)}`).join('<br>');
    tip.style.display = 'block'; const bx = (ev.clientX - rc.left); tip.style.left = Math.min(bx + 12, rc.width - 190) + 'px'; tip.style.top = '12px';
  };
  svg.onmouseleave = () => { tip.style.display = 'none'; const xl = svg.querySelector('#resChart-x'); if (xl) xl.setAttribute('visibility', 'hidden'); };
}
function spark(row) {
  const R = RUN, W = 200, H = 58, P = 3;
  const lines = RKEYS.filter(k => R[k] && R[k].O && R[k].O.nP).map(k => ({ k, s: runSeries(k, RES.kind, row.id, RES.v), t: stampHours(R[k].O) })).filter(l => l.s && l.s.length);
  if (!lines.length) return '';
  let lo = Infinity, hi = -Infinity, tEnd = 0; for (const l of lines) { for (const x of l.s) { if (x < lo) lo = x; if (x > hi) hi = x; } tEnd = Math.max(tEnd, l.t[l.t.length - 1]); }
  if (hi - lo < 1e-12) { hi = lo + 1; } tEnd = Math.max(tEnd, 1e-9);
  const X = h => P + (W - 2 * P) * h / tEnd, Y = y => P + (H - 2 * P) * (1 - (y - lo) / (hi - lo));
  let g = `<rect x="0" y="0" width="${W}" height="${H}" fill="none"/>`;
  for (const k of ['dw', 'stock', 'kw']) {
    const l = lines.find(x => x.k === k); if (!l) continue;
    const n = l.s.length, stride = Math.max(1, Math.floor(n / 120)); let d = '';
    for (let p = 0; p < n; p += stride) d += (d ? 'L' : 'M') + X(l.t[p]).toFixed(1) + ' ' + Y(l.s[p]).toFixed(1);
    d += 'L' + X(l.t[n - 1]).toFixed(1) + ' ' + Y(l.s[n - 1]).toFixed(1);
    g += `<path d="${d}" fill="none" stroke="${cssv(RSTYLE[k][0])}" stroke-width="${k === 'kw' ? 1.8 : 1.4}" ${RSTYLE[k][1] ? `stroke-dasharray="${RSTYLE[k][1]}"` : ''}/>`;
  }
  return `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true">${g}</svg>`;
}
function gallery() {
  const list = filteredRows(), n = list.length, pages = Math.max(1, Math.ceil(n / GAL_PER_PAGE));
  if (RES.page >= pages) RES.page = pages - 1;
  const O = resBase(), vn = varNames(O, RES.kind)[RES.v] || '';
  $('#galTitle').textContent = `Every ${RES.kind === 'sub' ? 'subcatchment' : RES.kind === 'node' ? 'node' : RES.kind === 'link' ? 'link' : 'system series'}, graphed: ${vn}`;
  $('#galPage').textContent = n ? `${(RES.page * GAL_PER_PAGE + 1).toLocaleString()}–${Math.min(n, (RES.page + 1) * GAL_PER_PAGE).toLocaleString()} of ${n.toLocaleString()}` : 'none';
  $('#galPrev').disabled = RES.page === 0; $('#galNext').disabled = (RES.page + 1) * GAL_PER_PAGE >= n;
  $('#gallery').innerHTML = list.slice(RES.page * GAL_PER_PAGE, (RES.page + 1) * GAL_PER_PAGE).map(r => {
    const sub = r.ks ? (r.ks.same ? 'same bytes as stock' : `gap to stock ${fmt(r.ks.gap, 3)}`) : r.kd ? `gap to dynamic wave ${fmt(r.kd.gap, 3)}` : (r.pk ? `peak ${fmt(r.pk.peak, 3)}` : 'no results');
    return `<button type="button" class="gcard" data-id="${esc(r.id)}"><div class="gid">${esc(r.id)}</div><div class="gsub">${esc(sub)}${r.pk ? ` · peak ${fmt(r.pk.peak, 3)}` : ''}</div>${spark(r)}</button>`;
  }).join('');
  $$('#gallery .gcard').forEach(b => b.addEventListener('click', () => { RES.sel = b.dataset.id; const o = [...$('#objSel').options].find(x => x.value === RES.sel); if (o) o.selected = true; drawResChart(); $('#resChart').scrollIntoView({ behavior: 'smooth', block: 'center' }); }));
}
function cmpTable() {
  const rows = sortedRows(), O = resBase(); if (!O) return;
  const vn = varNames(O, RES.kind)[RES.v] || '', haveS = !!(RUN.stock && RUN.stock.O && RUN.stock.O.nP), haveD = !!(RUN.dw && RUN.dw.O && RUN.dw.O.nP);
  const only = $('#cmpDiffOnly').checked, show = only ? rows.filter(r => r.ks && !r.ks.same) : rows;
  $('#cmpTitle').textContent = `${vn}: swmm5-kw against stock 5.2.4, same routing and dynamic wave`;
  const nSame = rows.filter(r => r.ks && r.ks.same).length, nDiff = rows.filter(r => r.ks && !r.ks.same).length;
  const big = rows.filter(r => r.ks).reduce((m, r) => (!m || r.ks.gap > m.ks.gap) ? r : m, null), bigD = rows.filter(r => r.kd).reduce((m, r) => (!m || r.kd.gap > m.kd.gap) ? r : m, null);
  const tile = (n, l) => `<div class="tile"><div class="n">${n}</div><div class="l">${l}</div></div>`;
  $('#cmpTiles').innerHTML = [
    tile(rows.length.toLocaleString(), 'objects compared'),
    tile(haveS ? nSame.toLocaleString() : '–', haveS ? 'same bytes as stock, same routing' : 'stock, same routing, wrote no results' + (RUN.stock && RUN.stock.R.errs.length ? ' (ERROR ' + [...new Set(RUN.stock.R.errs.map(e => e.code))].join(', ') + ')' : '')),
    tile(haveS ? nDiff.toLocaleString() : '–', 'differ from stock'),
    tile(big ? fmt(big.ks.gap, 3) : (bigD ? fmt(bigD.kd.gap, 3) : '–'), big ? `largest gap to stock (${esc(big.id)})` : bigD ? `largest gap to dynamic wave (${esc(bigD.id)})` : 'largest gap'),
  ].join('');
  const pc = p => p ? `<td class="num">${fmt(p.peak, 3)}<div class="faint" style="font-size:10.5px">hour ${fmt(p.at, 2)}</div></td>` : '<td class="num">–</td>';
  const gc = (g, p) => g ? `<td class="num">${fmt(g.gap, 4)}${p && Math.abs(p.peak) > 1e-9 ? `<div class="faint" style="font-size:10.5px">${(100 * g.gap / Math.abs(p.peak)).toFixed(2)}% of peak</div>` : ''}</td>` : '<td class="num">–</td>';
  $('#cmpTable').innerHTML = `<thead><tr><th>ID</th><th class="num">Peak, stock 5.2.4 same routing</th><th class="num">Peak, swmm5-kw</th><th class="num">Peak, stock 5.2.4 dynamic wave</th><th class="num">Largest gap, swmm5-kw vs stock same routing</th><th class="num">Largest gap, swmm5-kw vs stock dynamic wave</th><th>Same bytes as stock</th></tr></thead><tbody>` +
    show.slice(0, 1000).map(r => `<tr data-id="${esc(r.id)}" style="cursor:pointer"><td>${esc(r.id)}</td>${pc(r.ps)}${pc(r.pk)}${pc(r.pd)}${gc(r.ks, r.ps)}${gc(r.kd, r.pd)}<td>${r.ks ? (r.ks.same ? '<span class="tag ok">same</span>' : '<span class="tag hi">differs</span>') : '<span class="faint">–</span>'}</td></tr>`).join('') +
    (show.length > 1000 ? `<tr><td colspan="7" class="muted">${(show.length - 1000).toLocaleString()} more in the CSV</td></tr>` : '') + (show.length ? '' : `<tr><td colspan="7" class="muted">${only ? 'Every object has the same bytes as stock.' : 'Nothing to compare.'}</td></tr>`) + '</tbody>';
  $$('#cmpTable tbody tr[data-id]').forEach(tr => tr.addEventListener('click', () => { RES.sel = tr.dataset.id; const o = [...$('#objSel').options].find(x => x.value === RES.sel); if (o) o.selected = true; drawResChart(); $('#resChart').scrollIntoView({ behavior: 'smooth', block: 'center' }); }));
  if (!haveD) $('#cmpTable').querySelectorAll('th')[3].textContent += ' (not run)';
}
$('#cmpCsv').addEventListener('click', () => {
  if (!RUN || !RES.rows) { toast('Run a model first.'); return; }
  const O = resBase(), vn = varNames(O, RES.kind)[RES.v], m = RUN.meta, v = x => (x == null || !isFinite(x)) ? '' : x;
  const lines = [`# ${m.name}; ${RES.kind}; ${vn}; routing ${m.routing}; split ${RULES[m.split]}; loops ${m.loop ? 'iterated' : 'off'}; reverse ${m.reverse ? 'on' : 'off'}; run ${m.at.toISOString()}`,
    '# peak = value of largest magnitude, signed; gap = largest difference at one reporting period; same_bytes = every value bit for bit equal to stock',
    'id,peak_stock,hour_stock,peak_swmm5kw,hour_swmm5kw,peak_dynwave,hour_dynwave,gap_kw_vs_stock,gap_kw_vs_dynwave,same_bytes_as_stock'];
  for (const r of sortedRows()) lines.push([JSON.stringify(r.id), r.ps && r.ps.peak, r.ps && r.ps.at, r.pk && r.pk.peak, r.pk && r.pk.at, r.pd && r.pd.peak, r.pd && r.pd.at, r.ks && r.ks.gap, r.kd && r.kd.gap, r.ks ? (r.ks.same ? 'yes' : 'no') : ''].map(v).join(','));
  save(`${m.name.replace(/\.inp$/i, '')}_${RES.kind}_${vn.replace(/ \(.*\)$/, '').replace(/\W+/g, '_').toLowerCase()}_compare.csv`, lines.join('\n') + '\n', 'text/csv');
});

/* ---- files */
function fileTable() {
  const R = RUN, base = R.meta.name.replace(/\.inp$/i, '');
  $('#filesTitle').textContent = `What each engine wrote for ${R.meta.name}`;
  const kb = n => n >= 1048576 ? (n / 1048576).toFixed(2) + ' MB' : (n / 1024).toFixed(1) + ' KB';
  $('#fileTable').innerHTML = `<thead><tr><th>Run</th><th>Status</th><th>Routing</th><th class="num">Report periods</th><th class="num">.rpt</th><th class="num">.out</th><th>.out SHA-256</th><th>Save</th></tr></thead><tbody>` +
    RKEYS.map(k => {
      const r = R[k]; if (!r) return `<tr><td>${RNAME[k]}</td><td colspan="7" class="muted">${k === 'dw' ? (R.routing === 'DYNWAVE' ? 'not needed: the file already routes DYNWAVE' : 'not run') : 'not run'}</td></tr>`;
      const rt = k === 'dw' ? 'DYNWAVE' : R.routing;
      return `<tr><td><span class="dot" style="display:inline-block;background:${cssv(RSTYLE[k][0])};margin-right:6px"></span>${RNAME[k]}</td><td>${statusTag(r)}</td><td>${rt}${k === 'kw' ? `<div class="faint">split ${RULES[R.split]}, loops ${R.loop ? 'iterated' : 'off'}${R.reverse ? ', reversed' : ''}</div>` : ''}</td>` +
        `<td class="num">${r.O ? r.O.nP.toLocaleString() : '0'}</td><td class="num">${kb((r.rpt || '').length)}</td><td class="num">${r.out ? kb(r.out.length) : '–'}</td><td><code>${r.sha ? r.sha.slice(0, 16) + '…' : 'none'}</code></td>` +
        `<td><div class="row" style="gap:6px"><button class="btn ghost" type="button" data-save="${k}:rpt">.rpt</button><button class="btn ghost" type="button" data-save="${k}:out" ${r.out && r.out.length ? '' : 'disabled'}>.out</button><button class="btn ghost" type="button" data-save="${k}:inp">.inp</button></div></td></tr>`;
    }).join('') + '</tbody>';
  $$('#fileTable [data-save]').forEach(b => b.addEventListener('click', () => {
    const [k, what] = b.dataset.save.split(':'), r = R[k], tag = k === 'kw' ? 'swmm5kw' : k === 'stock' ? 'stock' : 'dynwave';
    if (what === 'rpt') save(`${base}_${tag}.rpt`, r.rpt, 'text/plain');
    else if (what === 'out') save(`${base}_${tag}.out`, new Blob([r.out], { type: 'application/octet-stream' }));
    else save(`${base}_${tag}.inp`, k === 'dw' ? setRouting(R.inp, 'DYNWAVE') : R.inp, 'text/plain');
  }));
}

/* ---- reports: whole, by section, and the lines where swmm5-kw differs from stock */
const VOLATILE = /Analysis begun on|Analysis ended on|Total elapsed time/;
function rptSections(t) {
  const lines = t.split(/\r?\n/), secs = []; let cur = { title: 'Header', start: 0 };
  for (let i = 1; i + 1 < lines.length; i++) {
    if (/^\s*\*{8,}\s*$/.test(lines[i - 1]) && /^\s*\*{8,}\s*$/.test(lines[i + 1]) && lines[i].trim()) { cur.end = i - 1; secs.push(cur); cur = { title: lines[i].trim(), start: i - 1 }; }
  }
  cur.end = lines.length; secs.push(cur);
  return { lines, secs: secs.filter(s => s.end > s.start) };
}
function lis(pairs) {   // longest increasing subsequence on pairs[k][0], pairs already sorted by [1]
  const tails = [], prev = new Int32Array(pairs.length).fill(-1), idx = [];
  for (let k = 0; k < pairs.length; k++) {
    const v = pairs[k][0]; let lo = 0, hi = tails.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (pairs[tails[m]][0] < v) lo = m + 1; else hi = m; }
    if (lo > 0) prev[k] = tails[lo - 1]; tails[lo] = k;
  }
  let k = tails.length ? tails[tails.length - 1] : -1; while (k >= 0) { idx.push(pairs[k]); k = prev[k]; }
  return idx.reverse();
}
function diffLines(A, B) {   // patience-style line diff: unique-line anchors, then small LCS tables
  const ops = [];
  (function rec(a0, a1, b0, b1, depth) {
    while (a0 < a1 && b0 < b1 && A[a0] === B[b0]) { ops.push([' ', a0, b0]); a0++; b0++; }
    const tail = []; while (a1 > a0 && b1 > b0 && A[a1 - 1] === B[b1 - 1]) { a1--; b1--; tail.push([' ', a1, b1]); }
    if (a0 === a1) { for (let j = b0; j < b1; j++) ops.push(['+', -1, j]); }
    else if (b0 === b1) { for (let i = a0; i < a1; i++) ops.push(['-', i, -1]); }
    else {
      const ca = new Map(), cb = new Map();
      for (let i = a0; i < a1; i++) ca.set(A[i], ca.has(A[i]) ? -1 : i);
      for (let j = b0; j < b1; j++) cb.set(B[j], cb.has(B[j]) ? -1 : j);
      const pairs = []; for (let j = b0; j < b1; j++) { const i = ca.get(B[j]); if (i != null && i >= 0 && cb.get(B[j]) === j) pairs.push([i, j]); }
      const anchors = depth < 40 ? lis(pairs) : [];
      if (anchors.length) {
        let pa = a0, pb = b0;
        for (const [i, j] of anchors) { rec(pa, i, pb, j, depth + 1); ops.push([' ', i, j]); pa = i + 1; pb = j + 1; }
        rec(pa, a1, pb, b1, depth + 1);
      } else if ((a1 - a0) * (b1 - b0) <= 160000) {
        const n = a1 - a0, m = b1 - b0, T = new Uint16Array((n + 1) * (m + 1));
        for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) T[i * (m + 1) + j] = A[a0 + i] === B[b0 + j] ? T[(i + 1) * (m + 1) + j + 1] + 1 : Math.max(T[(i + 1) * (m + 1) + j], T[i * (m + 1) + j + 1]);
        let i = 0, j = 0;
        while (i < n && j < m) { if (A[a0 + i] === B[b0 + j]) { ops.push([' ', a0 + i, b0 + j]); i++; j++; } else if (T[(i + 1) * (m + 1) + j] >= T[i * (m + 1) + j + 1]) { ops.push(['-', a0 + i, -1]); i++; } else { ops.push(['+', -1, b0 + j]); j++; } }
        for (; i < n; i++) ops.push(['-', a0 + i, -1]); for (; j < m; j++) ops.push(['+', -1, b0 + j]);
      } else { for (let i = a0; i < a1; i++) ops.push(['-', i, -1]); for (let j = b0; j < b1; j++) ops.push(['+', -1, j]); }
    }
    for (let k = tail.length - 1; k >= 0; k--) ops.push(tail[k]);
  })(0, A.length, 0, B.length, 0);
  return ops;
}
function reportsView() {
  const R = RUN, keys = RKEYS.filter(k => R[k]);
  const choices = keys.map(k => [k, RNAME[k]]); if (R.stock && R.kw) choices.push(['diff', 'Where swmm5-kw differs from stock']);
  if (!choices.some(c => c[0] === RES.rptKey)) RES.rptKey = choices[0][0];
  $('#rptSeg2').innerHTML = choices.map(([k, n]) => `<button type="button" data-k="${k}" class="${k === RES.rptKey ? 'on' : ''}">${esc(n)}</button>`).join('');
  $$('#rptSeg2 button').forEach(b => b.addEventListener('click', () => { RES.rptKey = b.dataset.k; reportsView(); }));
  const view = $('#rptView'), jump = $('#rptJump');
  if (RES.rptKey !== 'diff') {
    const t = R[RES.rptKey].rpt || '', { lines, secs } = rptSections(t);
    const cap = 120000; let shown = 0;
    view.innerHTML = secs.map((s, i) => { if (shown > cap) return ''; const part = lines.slice(s.start, s.end); shown += part.length; return `<pre id="rs-${i}">${esc(part.join('\n'))}</pre>`; }).join('') + (shown > cap ? `<pre>… the report continues past ${cap.toLocaleString()} lines; save it to read the rest</pre>` : '');
    jump.innerHTML = '<option value="">Jump to a section…</option>' + secs.map((s, i) => `<option value="${i}">${esc(s.title)}</option>`).join(''); jump.disabled = secs.length < 2;
    $('#rptNote2').textContent = `${RNAME[RES.rptKey]}: ${lines.length.toLocaleString()} lines, ${secs.length} sections.`;
  } else {
    const A = (R.stock.rpt || '').split(/\r?\n/), B = (R.kw.rpt || '').split(/\r?\n/), key = s => VOLATILE.test(s) ? '@@time@@' : s;
    const ops = diffLines(A.map(key), B.map(key)), ctx = 3, keep = new Uint8Array(ops.length);
    ops.forEach((o, i) => { if (o[0] !== ' ') for (let d = -ctx; d <= ctx; d++) if (i + d >= 0 && i + d < ops.length) keep[i + d] = 1; });
    let html = '', gap = 0, shown = 0, nAdd = 0, nDel = 0;
    ops.forEach(o => { if (o[0] === '+') nAdd++; else if (o[0] === '-') nDel++; });
    for (let i = 0; i < ops.length && shown < 6000; i++) {
      const o = ops[i]; if (!keep[i]) { gap++; continue; }
      if (gap) { html += `<pre class="hunk">… ${gap.toLocaleString()} identical line${gap > 1 ? 's' : ''}</pre>`; gap = 0; }
      const txt = o[0] === '+' ? B[o[2]] : A[o[1]];
      html += `<pre class="${o[0] === '+' ? 'add' : o[0] === '-' ? 'del' : ''}">${o[0]} ${esc(txt)}</pre>`; shown++;
    }
    if (gap) html += `<pre class="hunk">… ${gap.toLocaleString()} identical line${gap > 1 ? 's' : ''}</pre>`;
    view.innerHTML = (nAdd + nDel) ? html : '<pre>The two reports are the same line for line, apart from the run times.</pre>';
    jump.innerHTML = '<option value="">Sections are listed in the single reports</option>'; jump.disabled = true;
    $('#rptNote2').textContent = (nAdd + nDel) ? `Lines marked − are stock's, + are swmm5-kw's; ${nDel.toLocaleString()} stock lines and ${nAdd.toLocaleString()} swmm5-kw lines differ. The analysis dates and elapsed time are not counted as differences.` : '';
  }
}
$('#rptJump').addEventListener('change', () => { const i = $('#rptJump').value; if (i === '') return; const el = document.getElementById('rs-' + i), view = $('#rptView'); if (el) view.scrollTop = el.offsetTop - view.offsetTop; });
