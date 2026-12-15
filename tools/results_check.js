// Results tab check: run a model through the three engines in the page, then exercise every part of the tab.
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
const OUT = process.argv[2] || '/tmp'; const MODEL = process.argv[3] || ''; const ROUTE = process.argv[4] || 'KINWAVE';
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1360, height: 1000 } }); const errs = [];
  p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error' && !/ERR_TUNNEL|fonts/.test(m.text())) errs.push(m.text()); });
  await p.goto('file://' + path.resolve(__dirname, '../dist/swmm5-kw.html'));
  await p.evaluate(() => { const w = document.getElementById('welcome'); if (w) w.hidden = true; });
  await p.waitForFunction(() => !document.getElementById('runBtn').disabled, null, { timeout: 60000 });
  if (MODEL) { const text = fs.readFileSync(MODEL, 'latin1'); await p.evaluate(([n, t]) => setModel(n, t), [path.basename(MODEL), text]); }
  else await p.selectOption('#modelSel', { index: +(process.env.IDX || 1) });
  await p.selectOption('#routingSel', ROUTE);
  if (process.env.REV) await p.check('#revOn');
  await p.click('#runBtn');
  await p.waitForFunction(() => RUN && !BUSY, null, { timeout: 900000 });
  await p.evaluate(() => showView('results'));
  await p.waitForFunction(() => RES.rows && RES.rows.length >= 0 && !/Comparing/.test(document.getElementById('objNote').textContent), null, { timeout: 120000 });
  const info = await p.evaluate(() => ({ name: RUN.meta.name, files: [...document.querySelectorAll('#fileTable tbody tr')].map(r => r.innerText.replace(/\s+/g, ' ').slice(0, 160)),
    vars: [...document.querySelectorAll('#varSel option')].map(o => o.textContent), objs: document.querySelectorAll('#objSel option').length, note: document.getElementById('objNote').textContent,
    gallery: document.querySelectorAll('#gallery .gcard').length, cmpRows: document.querySelectorAll('#cmpTable tbody tr').length, tiles: document.getElementById('cmpTiles').innerText.replace(/\n+/g, ' | '),
    title: document.getElementById('gTitle').textContent, paths: document.querySelectorAll('#resChart path').length, diffPaths: document.querySelectorAll('#resDiff path').length,
    stats: document.getElementById('gStats').innerText.replace(/\t/g, ' ').split('\n').slice(0, 4), rptNote: document.getElementById('rptNote2').textContent, sections: document.querySelectorAll('#rptJump option').length }));
  await p.screenshot({ path: OUT + '/results_top.png', fullPage: false });
  await p.evaluate(() => document.getElementById('gallery').scrollIntoView()); await p.screenshot({ path: OUT + '/results_gallery.png' });
  // nodes, depth; then the report difference view
  await p.click('#kindSeg button[data-k="node"]'); await p.waitForFunction(() => RES.kind === 'node' && RES.rows && RES.rowsKey.startsWith('node'), null, { timeout: 120000 });
  const nodeInfo = await p.evaluate(() => ({ objs: document.querySelectorAll('#objSel option').length, title: document.getElementById('gTitle').textContent, note: document.getElementById('objNote').textContent }));
  const hasDiff = await p.evaluate(() => !!document.querySelector('#rptSeg2 button[data-k="diff"]'));
  if (hasDiff) { await p.click('#rptSeg2 button[data-k="diff"]'); }
  const diffInfo = await p.evaluate(() => ({ note: document.getElementById('rptNote2').textContent, adds: document.querySelectorAll('#rptView pre.add').length, dels: document.querySelectorAll('#rptView pre.del').length }));
  await p.evaluate(() => document.getElementById('rptView').scrollIntoView()); await p.screenshot({ path: OUT + '/results_report.png' });
  // light theme redraw and the CSV button
  await p.evaluate(() => applyTheme('light')); await p.evaluate(() => document.getElementById('resChart').scrollIntoView({ block: 'center' })); await p.screenshot({ path: OUT + '/results_light.png' });
  const dl = p.waitForEvent('download', { timeout: 15000 }).catch(() => null); await p.click('#cmpCsv'); const d = await dl;
  console.log(JSON.stringify({ info, nodeInfo, diffInfo, csv: d ? d.suggestedFilename() : null, errs }, null, 1));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
