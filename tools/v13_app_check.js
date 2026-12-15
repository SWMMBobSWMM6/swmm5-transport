// The app's engine v1.3 controls in Chromium: an option ticked reaches the engine and the page says
// so; "Let the file decide" runs a ;;KW_OPTIONS file with no settings passed; ticking an option
// marks an earlier result out of date.   node tools/v13_app_check.js [dist/swmm5-kw.html]
const { chromium } = require('playwright'), path = require('path');
const page0 = path.resolve(process.argv[2] || path.join(__dirname, '..', 'dist', 'swmm5-kw.html'));
(async () => {
  const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: 1300, height: 1000 } });
  const errs = []; pg.on('pageerror', e => errs.push(String(e)));
  await pg.goto('file://' + page0);
  await pg.waitForFunction(() => !document.querySelector('#runBtn').disabled, null, { timeout: 120000 });
  const pick = name => pg.evaluate(n => { const s = document.querySelector('#modelSel'); const o = [...s.options].find(o => o.textContent.startsWith(n)); s.value = o.value; s.dispatchEvent(new Event('change')); }, name);
  const run = async () => { await pg.evaluate(() => document.querySelector('#runBtn').click()); await pg.waitForFunction(() => !document.querySelector('#runBtn').disabled && document.querySelector('#eng-kw .tag'), null, { timeout: 300000 }); };
  const out = {}; let ok = true; const check = (k, v) => { out[k] = v; if (!v) ok = false; };
  // 1. INLET on the steep split
  await pick('inlet_steep.inp');
  await pg.evaluate(() => { document.querySelector('#featBox').open = true; document.querySelector('.feat[data-name="INLET"]').click(); });
  check('count shows INLET', (await pg.textContent('#featCount')).includes('INLET'));
  await run();
  const what = await pg.textContent('#eng-kw .what'); check('kw card names INLET', what.includes('INLET'));
  const lines = await pg.evaluate(() => (document.querySelector('#kwLists pre.v13lines') || {}).textContent || '');
  check('report line: Options on INLET', /Options on[^\n]*INLET/.test(lines));
  // 2. ticking another option marks the result out of date
  await pg.evaluate(() => document.querySelector('.feat[data-name="ENVELOPE"]').click());
  check('stale after ENVELOPE ticked', await pg.evaluate(() => !document.querySelector('#staleBar').classList.contains('hidden')));
  await pg.evaluate(() => { document.querySelectorAll('.feat').forEach(c => { if (c.checked) c.click(); }); });
  // 3. the file decides
  await pick('split_pragma.inp');
  await pg.evaluate(() => document.querySelector('#pragmaOn').click());
  await run();
  const stockTag = await pg.textContent('#eng-stock .tag'), kwTag = await pg.textContent('#eng-kw .tag');
  check('stock refuses (ERROR 133)', /ERROR 133/.test(stockTag)); check('swmm5-kw runs from the file\'s line', /ran/.test(kwTag));
  const l2 = await pg.evaluate(() => (document.querySelector('#kwLists pre.v13lines') || {}).textContent || '');
  check('report line: settings from the file', l2.includes('Settings from the ;;KW_OPTIONS line'));
  check('kw card says the file decided', (await pg.textContent('#eng-kw .what')).includes(';;KW_OPTIONS'));
  check('no page errors', errs.length === 0);
  console.log(JSON.stringify(out, null, 1)); console.log(ok ? 'v1.3 app check: all pass' : 'v1.3 app check: FAILED');
  await b.close(); process.exitCode = ok ? 0 : 1;
})();
