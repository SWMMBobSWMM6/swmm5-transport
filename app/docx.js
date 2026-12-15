// The Doc essay as a Word file, from the same app/doc/essay.json and figures the Doc tab uses.
//   node app/docx.js            writes dist/swmm5-transport-doc.docx (needs rsvg-convert for the figures)
const fs = require('fs'), path = require('path'), os = require('os'), { execFileSync } = require('child_process');
const { Document, Packer, Paragraph, TextRun, HeadingLevel, ImageRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, ExternalHyperlink, LevelFormat, BorderStyle } = require('docx');
const R = path.join(__dirname, '..');
const E = JSON.parse(fs.readFileSync(path.join(R, 'app/doc/essay.json'), 'utf8'));
const F = JSON.parse(fs.readFileSync(path.join(R, 'app/doc/figs.json'), 'utf8'));
const CX = JSON.parse(fs.readFileSync(path.join(R, 'results/complexity-transport.json'), 'utf8'));
const PLACE = { 'fig-mechanism': 2, 'fig-math': 2, 'fig-limits': 4, 'fig-datapath': 1, 'fig-result': 3, 'fig-compare': 4, 'fig-corpus': 6 };
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'trdoc-'));
function png(fid) {
  const svg = path.join(tmp, fid + '.svg'), out = path.join(tmp, fid + '.png');
  if (!fs.existsSync(out)) { fs.writeFileSync(svg, F[fid].print); execFileSync('rsvg-convert', ['-w', '1520', svg, '-o', out]); }
  return fs.readFileSync(out);
}
const FONT = 'Georgia', UI = 'Arial';
const para = (t, o = {}) => new Paragraph({ spacing: { after: 140, line: 300 }, ...o, children: [new TextRun({ text: t, font: FONT, size: 22, ...(o.run || {}) })] });
const one = t => new Paragraph({ spacing: { after: 160 }, children: [new TextRun({ text: t, font: FONT, size: 22, italics: true, color: '4F5D6E' })] });
const h2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, spacing: { before: 320, after: 100 }, children: [new TextRun({ text: t, font: UI, size: 30, bold: true, color: '1E3A5F' })] });
const h3 = t => new Paragraph({ spacing: { before: 200, after: 80 }, children: [new TextRun({ text: t, font: UI, size: 24, bold: true, color: '1E3A5F' })] });
function figure(fid, cap) {
  const f = F[fid], w = 624, h = Math.round(624 * f.h / f.w);
  return [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 60 }, children: [new ImageRun({ type: 'png', data: png(fid), transformation: { width: w, height: h }, altText: { title: fid, description: cap || f.caption, name: fid } })] }),
    new Paragraph({ spacing: { after: 220 }, children: [new TextRun({ text: cap || f.caption, font: UI, size: 18, color: '4F5D6E' })] })];
}
const cellB = { top: { style: BorderStyle.SINGLE, size: 4, color: 'CFD8E3' }, bottom: { style: BorderStyle.SINGLE, size: 4, color: 'CFD8E3' }, left: { style: BorderStyle.SINGLE, size: 4, color: 'CFD8E3' }, right: { style: BorderStyle.SINGLE, size: 4, color: 'CFD8E3' } };
function table(rows, widths, head) {
  const total = widths.reduce((a, b) => a + b, 0);
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: rows.map((r, i) => new TableRow({ children: r.map((c, j) => new TableCell({ width: { size: widths[j], type: WidthType.DXA }, borders: cellB,
      shading: head && i === 0 ? { type: ShadingType.CLEAR, color: 'auto', fill: 'EEF3F8' } : undefined,
      margins: { top: 60, bottom: 60, left: 100, right: 100 },
      children: [new Paragraph({ alignment: j > 0 && /^[\d.,%-]+$/.test(String(c)) ? AlignmentType.RIGHT : AlignmentType.LEFT, children: [new TextRun({ text: String(c), font: UI, size: 18, bold: head && i === 0 })] })] })) })) });
}
const S = E.summaries, kids = [];
kids.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: E.title, font: UI, size: 40, bold: true, color: '0B1220' })] }));
kids.push(new Paragraph({ spacing: { after: 60 }, children: [new TextRun({ text: E.subtitle, font: UI, size: 24, color: '1F6FD1', bold: true })] }));
kids.push(new Paragraph({ spacing: { after: 240 }, children: [new TextRun({ text: E.byline, font: UI, size: 20, color: '4F5D6E' })] }));
kids.push(h2('What is unique about this app'), one('As far as we know, it is the only engine that runs Transport\'s conduit routing with SWMM5\'s objects around it.'));
E.unique.forEach(t => kids.push(para(t)));
kids.push(h3('In one sentence'), para(S.one_sentence), h3('In one paragraph'), para(S.one_paragraph));
kids.push(h2(`${E.questions.length} questions to answer before you read on`), one('Work out an answer to each before reading further.'), para(E.questions_intro));
E.questions.forEach(q => kids.push(new Paragraph({ numbering: { reference: 'qs', level: 0 }, spacing: { after: 100 }, children: [new TextRun({ text: q.q, font: FONT, size: 22 })] })));
kids.push(h3('In one page'));
S.one_page.forEach((t, i) => { kids.push(para(t)); if (i === S.one_page_image.after) kids.push(...figure(S.one_page_image.figure, S.one_page_image.caption)); });
for (const sec of E.sections) {
  kids.push(h2(sec.h), one(sec.s));
  const figs = sec.figures || [];
  sec.body.forEach((t, i) => { kids.push(para(t)); figs.filter(f => PLACE[f] === i).forEach(f => kids.push(...figure(f))); });
  figs.filter(f => (PLACE[f] || 0) >= sec.body.length).forEach(f => kids.push(...figure(f)));
  if (sec.related) E.related.forEach(r => kids.push(new Paragraph({ numbering: { reference: 'rel', level: 0 }, spacing: { after: 100 }, children: [
    new ExternalHyperlink({ link: r.url, children: [new TextRun({ text: r.name, style: 'Hyperlink', font: FONT, size: 22 })] }),
    new TextRun({ text: '. ' + r.why + ' ' + r.url, font: FONT, size: 22 })] })));
}
kids.push(h2('Answers to the opening questions'), one('Each answer rests on a number in the essay above.'));
E.questions.forEach(q => { kids.push(new Paragraph({ spacing: { after: 60 }, children: [new TextRun({ text: q.q, font: FONT, size: 22, bold: true })] })); kids.push(para(q.a)); });
const o = CX.own, g = o.groups;
kids.push(h2('How complex is this app'), one(`It scores ${o.total} on the SWMM App Complexity Meter, where HydroCouple is 100.`));
kids.push(para(`Complexity index ${o.total}. The first table gives its four parts. Measured on the ${o.files} files this work adds. With the whole SWMM5 engine it extends, the index is ${CX.shipped.total}. The page's own code alone scores ${CX.page.total}.`, { run: { bold: false } }));
kids.push(table([['Part', 'Score'], ['Size', String(g.size)], ['Structure', String(g.structure)], ['Test evidence', String(g.tests)], ['SWMM vocabulary', String(g.swmm)]], [4400, 2000], true));
kids.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
kids.push(table([['Count', 'This work', 'HydroCouple', 'Score']].concat(o.rows.map(r => [r.name, r.value.toLocaleString('en-US'), r.anchor.toLocaleString('en-US'), r.score])), [3600, 1900, 1900, 1400], true));
kids.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
kids.push(table(CX.carries, [5400, 3400], false));
kids.push(para(`Analyzer ${CX.analyzer}, baseline ${CX.baseline}, measured ${CX.date}. The index measures how much program there is, not whether it is right. The scale is logarithmic, 25 points per factor of ten. Left out: the compiled WebAssembly, the WASI shim, the generated page and the test networks. Most checks here run as scripts that compare numbers, so they leave few test markers for the analyzer to count.`, { spacing: { before: 160, after: 140 } }));
kids.push(new Paragraph({ spacing: { before: 200 }, children: [new TextRun({ text: 'Run it yourself: ', font: FONT, size: 22 }), new ExternalHyperlink({ link: E.run_link, children: [new TextRun({ text: E.run_link, style: 'Hyperlink', font: FONT, size: 22 })] })] }));
const doc = new Document({
  creator: 'Robert Dickinson', title: E.title, description: E.summaries.one_sentence,
  numbering: { config: [{ reference: 'qs', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
                        { reference: 'rel', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] }] },
  sections: [{ properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } }, children: kids }] });
Packer.toBuffer(doc).then(b => { fs.writeFileSync(path.join(R, 'dist', 'swmm5-transport-doc.docx'), b); console.log('dist/swmm5-transport-doc.docx', b.length, 'bytes'); });
