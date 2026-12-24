---
name: swmm5-kw
file: swmm5-kw.html
version: 1.3.0
date: 2026-12-04
author: Robert Dickinson
links: {netlify: not deployed, artifact: "https://claude.ai/artifact/QaFtX92xbzLnarHpToK5UC", repo: "https://github.com/SWMMBobSWMM6/swmm5-kw"}
engines:
  - {name: EPA SWMM, version: 5.2.4, source: "USEPA tag v5.2.4, commit 7952ca8 (repo commit 4cbd1eb)", build: "wasm32-wasi reactor, wasm/swmm524.wasm, sha256 9714657c0306f5673e287dbd1f71f371f8f3285fa8ad5542f0285db33f7f455f", license: public domain}
  - {name: swmm5-kw, version: "engine v1.3.1 (EPA 5.2.4 + KW/SF extension)", source: "github.com/SWMMBobSWMM6/swmm5-kw, patch/swmm524-kw.patch", build: "wasm32-wasi reactor, wasm/swmm524kw.wasm, 878,388 bytes, sha256 7b2ef97a5d2ffb4a17cfb9832532e94ac702f5d2e3109fe89d6e80b6eace8201", license: "public domain base; extension in Bob's repository"}
units: US customary (cfs, ft, ac-ft) as the model's FLOW_UNITS give them
ai_use: "Built with Claude (Anthropic) under Robert Dickinson's direction; this summary was written by Claude from the v1.3 build and its test runs, and updated for v1.3.1. See AI use."
---

# swmm5-kw: EPA SWMM 5.2.4 kinematic wave and steady flow that split junctions and run loops

## What it does

Runs any SWMM5 .inp three ways in the browser: stock EPA 5.2.4, swmm5-kw (the same engine whose kinematic wave and steady flow split junctions, pass weirs, orifices and outlets out of manholes, and iterate directed loops), and stock dynamic wave as a reference. Shows whether stock refused the model, how each split junction shared its water, every link's peak side by side, all three reports and output files, and graphs of every object. Version 1.3 adds eleven opt-in engine options and runs files that carry a `;;KW_OPTIONS` comment line. Tabs: Run, Results, Verify, About, Doc.

## How it computes

- Split junction, HEAD: one level y with `sum_k min(cap_k, barrels*beta*S(A(y - offset_k))) = Q`, by bisection (`kwmod.c allocate()`); CAPACITY: proportional to `barrels*min(Qfull, qLimit)`; AREA: proportional to last step's inlet area. Every outlet capped at `cap_k`; the excess stays at the node.
- Junction with a weir, orifice or outlet (v1.2): one common level y in every rule; conduits as in HEAD, regulators by SWMM5's own `link_getInflow` at depth y with free discharge (`allocateLevel()`).
- Loops: `toposort.c` breaks a cycle (fewest unsorted inflows, most sorted, smallest ID; WEIGHTED_CUTS: highest inlet offset, longest fill time first) and flags loop-closing links; each step is swept from a snapshot until the guesses settle (60 sweeps at most; halving from sweep 20, or AITKEN), the remainder booked to the receiving node.
- Kinematic wave (`kinwave.c`), per conduit and step: `dxdt*[WT*(aout - a2) + (1 - WT)*(ain - a1)] + WX*(qout - qin) + (1 - WX)*(q2 - q1) + q3 = 0`, WT = WX = 0.6, `ain = A(qin)`. STRICT_KW (v1.3): inflow capped at full flow before the solve; result -3 (no root, `f(0) = C2 > 0`): outflow 0 and `ain -= C2*WX/((1 - WT)*dxdt)`, not below 0; result -2: `qout = -(C1*aout + C2)`; root tolerance 1e-10 (stock `EPSIL = 0.001`). KW_STORAGE: conduit volume `0.6*a2 + 0.4*a1` (stock `0.5*(a1 + a2)`, `flowrout.c setNewLinkState`). ENVELOPE (v1.3.1): for `sFull < qin/Beta1 < sMax` the inlet area is the rising-limb area, by bisection on `[0, aMax]` (`kwmod_risingAofS`); v1.3 used `xsect_getAofS`, which returns the falling-limb area there (the full area for a circle).
- INLET: an outlet's flow at depth h above its inlet invert is at most q with `yc(q) + (1 + Ke)*q^2/(2g*A(yc)^2) = h` (bisection). ENVELOPE: section factor held at Smax above its peak (`beta*Smax` = 1.0757 x Qfull, circular), in the split and as `kinwave.c`'s inflow limit.
- FLAT: adverse conduit of length <= 10 ft passes its inflow through; longer and ending at an outfall (or any, reversal off) set to slope 0.001 (beta, Qfull, Qmax scaled by sqrt(0.001/|S|)).
- Options set by the page: `swmm_setKwOptions(split, loop)`, `swmm_setKwReverse(r)`, `swmm_setKwFeatures(bits)` before `swmm_open`, in a fresh engine instance per run. "Let the file decide" passes none, so the file's `;;KW_OPTIONS` line applies. Option bits: INLET 1, ENVELOPE 2, AREA_GATE 4, DUMMY 8, FLAT 16, LOOP_SCOPE 32, WEIGHTED_CUTS 64, AITKEN 128, STRICT_KW 256, KW_STORAGE 512, HGL_CHECK 1024.

## Inputs and outputs

- Reads: a SWMM5 .inp (dropped, picked, or one of 26 test networks in the menu). The routing can be forced to KINWAVE or STEADY; the page writes nothing else into the file.
- Writes: each run's .inp, .rpt and .out for saving (Results tab); a CSV of link peaks; a GIF of the page; the Doc essay as .docx.

## Checks

Engine (tools in the repository; native builds GCC 13 and musl 1.2.4, wasm Clang 18 + wasi-libc):

- 18 gates on the shipped networks, all pass (`tools/gates.py`, `results/gates.json`), five of them for v1.3 and one for the v1.2.1 fix (AREA with a reopened outlet: flooding 3.718 -> 0.402 ac-ft, as HEAD).
- v1.3 with no v1.3 option against a v1.2 build: 830 run pairs on 29 networks, 828 identical; the 2 others are OWA user2 under STEADY with AREA, where the v1.2.1 AREA fix applies (v1.2 left up to 796 cfs at a junction; flooding 34.25 -> 16.19 ac-ft) (`tools/v13_null.py`).
- v1.3 options in wasm against native musl: 287 of 287 .out files byte-identical, 19 networks (`tools/v13_wasm_check.js`, rerun on v1.3.1).
- v1.3.1 against v1.3 with ENVELOPE off: 800 runs on 40 networks, 0 .out differences; with ENVELOPE on, the chain at 33.5 cfs: outfall peak 35.69 cfs (v1.3, more than went in) -> 33.56 cfs; SWMM 4.4H case c6 (box chain) peak +12.59% -> +1.10% (`tools/envelope_swmm4.py`).
- STRICT_KW + KW_STORAGE: routing continuity 0.000% on 18 of 20 kinematic-wave test networks, largest |error| 0.003%; chain 37.5 cfs -10.181% -> 0.000%; flat channel -11.013% -> 0.000% (`tools/v13_features.py`, `results/v13_features.json`).
- FLAT on the corpus what-if pass: Of the 230 models v1.2's reversal sent to ERROR 141, FLAT runs 205 to the end; of the 1,054 that stop on an adverse conduit (ERROR 115), FLAT runs 996 with reversal off and 984 with it on. With reversal off, 662 keep routing continuity within 1%, 141 between 1% and 5%, 192 beyond. Rerun with STRICT_KW and KW_STORAGE as well, 180 of the 332 beyond 1% come within it (117 stay beyond 5%). (`results/v13_whatif.json`).
- Earlier: 3,759 corpus models against stock 5.2.4, 3,737 identical, 0 different (v1.1, `results/summary.json`).

Page: `tools/app_check.js`, `tests/app/review2.test.js`, `tools/v13_app_check.js` (9 checks), in-page gate: 27 networks, 132 runs, all pass.

## What this does not show

1. Backwater, surcharge or flow reversal: kinematic wave has none. Loop results are screening, not design.
2. That STRICT_KW's timing is right: a front reaches the end of a 20,000 ft pipe at 230 min (stock KW 145, dynamic wave 160).
3. That the v1.3 options are right on real networks; INLET, ENVELOPE, AREA_GATE, WEIGHTED_CUTS and AITKEN were measured on small test networks only.
4. That FLAT's 10 ft and 0.001 are the right defaults (Claude's choices, unconfirmed).
5. HGL_CHECK uses kinematic-wave node depths, not a solved water surface.
6. No person has reviewed the C changes line by line.

## How to reproduce

`tools/build.sh build/kw`, then `tools/gates.py build/kw`, `tools/v13_features.py build/kw`, `node tools/v13_wasm_check.js build/kw`; v1.2 from git (`git archive 074276c src`) for `tools/v13_null.py`. `python3 app/build.py` builds this page; `node tools/v13_app_check.js` tests its v1.3 controls.

## Credits and licenses

EPA SWMM 5.2.4 (U.S. EPA, Lewis Rossman; public domain). swmm5-kw extension (Bob Dickinson's repository; written by Claude). @bjorn3/browser_wasi_shim 0.4.2 (MIT OR Apache-2.0). OWA user1 to user5 and the corpus from SWMMBobSWMM6/1729-SWMM5-Models-2030 at 9ee63bd. No license is stated for the page.

## AI use

The engine extension, this page, its tests and the Doc essay were made with Claude, Anthropic's AI model, under the direction of Robert (Bob) Dickinson. v1.3 (4 December 2026, Claude Opus 5.5): at Bob's request to make an outside list of upgrades, with his three choices (all opt-in, a screening mode for adverse conduits, a comment line rather than a keyword), Claude wrote the options, the tests and this summary, found the causes of stock findings F1 and F3, and checked the list against the 5.2.4 source. On 11 December 2026 Claude applied Bob's AREA patch (from another session) to v1.3 and, as v1.2.1, to v1.2, rebuilt both wasm engines and gated them. The checks are mechanical. On 15 December 2026 Claude made the v1.3.1 ENVELOPE fix at Bob's request and reran the checks. No person has reviewed the v1.3 or v1.3.1 changes.

## Changes

- 1.3.0 (2026-12-11): the v1.2.1 fix folded in (AREA no longer strands water when the open outlets left have no flow area; Bob's patch); wasm rebuilt.
- 1.3.1 (2026-12-15): engine v1.3.1, ENVELOPE's inlet area on the rising limb; wasm rebuilt; gates, app checks and the wasm check rerun.
- 1.3.0 (2026-12-04): engine v1.3 (eleven opt-in options, `;;KW_OPTIONS` line); options box and "Let the file decide" on the Run tab; nine v1.3 networks in the menu; v1.3 report lines on the swmm5-kw card; engine errors read only at a line's start; Doc essay section on v1.3; this file.
- 1.2 (2026-12-04): engine v1.2 (weirs, orifices, outlets; reversal); Results tab.
- 1.1 (2026-10-31): two allocation defects fixed; five ways the page could misreport a run fixed.
- 1.0 (2026-10-29): first release.
