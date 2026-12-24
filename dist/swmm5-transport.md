---
name: swmm5-transport
file: swmm5-transport.html
version: 0.1 (engine), app rebuilt 2026-12-24
date: 2026-12-24
author: Robert Dickinson
links: {repo: https://github.com/SWMMBobSWMM6/swmm5-transport, netlify: not yet deployed, artifact: see the claude.ai link Bob was sent}
engines:
  - {name: swmm5-transport, version: 0.1, base: swmm5-kw v1.3.1 (EPA SWMM 5.2.4 + KW/SF extension), new file: src/solver/tranrout.c, wasm: wasm/swmm524tr.wasm, sha256: dc4f55235e2a2201ff805840b86454b338960f6bf73913bffe0a2a10ff42d158, license: public domain (EPA base) plus Bob's changes}
  - {name: SWMM 4.4H (reference only, not in the page), source: SWMMEnablement/WCH_2004_SWMM44H, built with gfortran}
units: SI by default (m³/s, m, m³); US toggle in the header. Test files are CFS, as SWMM4 ran them.
ai_use: built with Claude (Anthropic); see AI use
---

# swmm5-transport: SWMM4 Transport block conduit routing inside SWMM 5.2.4

## What it does
- Adds a fourth routing method, `FLOW_ROUTING TRANSPORT`, to EPA SWMM 5.2.4.
- Each conduit is routed the way SWMM 4.4H's Transport block routes it (ROUTE.FOR, TRANS.FOR, FIRST.FOR). Everything else in the model stays SWMM5.
- The page runs one model three ways in one WebAssembly engine: TRANSPORT, KINWAVE (with the KW/SF extension) and DYNWAVE. It shows a summary table, a hydrograph overlay and the Transport report block.
- For 11 test networks it also overlays SWMM 4.4H's printed hydrograph.

## How it computes
Per conduit, per routing step:
- Full flow from the total-head slope: `WSLOPE = S0 + (y1 - y2)/L + (V1^2 - V2^2)/(2 g L)`, floored at `S0`. Then `Qf = Qs * sqrt(WSLOPE / S0)`, relaxed 0.5. Up to 4 passes (NITER), tolerance EPSIL 0.0001. Pass 1 uses start-of-step values. Qf carries over between steps.
- Supercritical flag (Transport's own): `(1.486/n) * sqrt(S0/32.2) * D^(1/6) * 0.3 >= 1` means no head-slope iteration.
- Capacity: inflow up to `PSIMAX * Qf` is taken (circular 1.076, otherwise sMax/sFull). Above that the pipe surcharges. It takes Qs, runs full at the inlet, and the excess is stored at the upstream junction without limit (SURGE2). The excess is offered again next step.
- Continuity: `psi(alpha) + C1 * alpha + C2 = 0` with weights WT = WD = 0.6, the same equation as SWMM5 kinwave.c.
- No-root rules: above maximum, outflow = inflow if inflow > Qf, else Qf. C2 > 0 gives zero. Otherwise last step's values. QMINRTE 1e-5 cfs.
- Two roots (rising or falling limb): take the first crossing met walking from last step's outlet area in the direction the inlet moved.
- Inlet area: `xsect_getAofS` below full section factor, bisection on [0, aMax] above it (see finding F-T1).
- Forks and loops: swmm5-kw v1.3.1 KW/SF extension, HEAD split and loop iteration on by default under TRANSPORT. Adverse conduits are refused (ERROR 115), as in stock.
- Fallback: if a Transport step produces NaN or Inf, that conduit falls back to stock kinwave for the step.

Turning it on:
- `FLOW_ROUTING TRANSPORT` in [OPTIONS] (stock EPA stops on it with ERROR 205).
- `;;KW_OPTIONS ROUTING=TRANSPORT` in a KINWAVE file (stock reads a comment).
- `swmm_setTransport(1)` before `swmm_open`. `swmm_getTransportStats(double v[9])` after the run.

## Inputs and outputs
- Reads a SWMM5 .inp (drop or pick). The page rewrites only the `FLOW_ROUTING` line for each of the three runs.
- Writes: the three .inp files, the three .rpt files, the SWMM4 deck for test cases, and a CSV of the plotted series.
- The .rpt gains a "TRANSPORT routing v0.1" header block and a "TRANSPORT Conduit Summary" table (wet steps, mean and max passes, max Qs, max and mean Qf/Qs, steps full, no-root steps).

## Checks
All mechanical. Source files in `results/` of the repo.
- Against SWMM 4.4H printed hydrographs, 11 paired networks (`tests/transport/harness.py`, `results/transport_harness.json`): TRANSPORT NSE 1.0000 on every case, peaks within 0.28%, volumes within 0.24%. KINWAVE worst NSE 0.9087, peak 10.95%, volume 12.95%. DYNWAVE peaks differ by up to 54.38%.
- Surcharge storage on c3: 17,392.8 ft³ (about 492 m³) over 114 one-minute steps. SWMM4 prints 1.74E+04 ft³ over 113 minutes.
- Null effect (`tools/transport_null.py`): Transport off gives the same .out and .rpt bytes as swmm5-kw v1.3.1 in 160 of 160 runs (40 networks, four KW/SF settings).
- WebAssembly against a native musl build of the same source: identical .out bytes in 292 of 292 runs (`tools/transport_wasm_check.js`).
- In this page, "Run all in this browser" on the Verify tab: 11 of 11 cases score as natively (headless Chromium, 15 December 2026).
- Corpus what-if (`tools/transport_whatif.py`): 3,218 DYNWAVE models from SWMMBobSWMM6/1729-SWMM5-Models-2030 forced to each method. DYNWAVE finished 2,862, KINWAVE 1,782, TRANSPORT 1,782 (the same set). Of the 1,009 where all three finished with flow to an outfall: routing continuity within 1% in 618 (DW), 699 (KW), 770 (TR). Flooding reported in 352 (DW), 394 (KW), 75 (TR). TRANSPORT stored a surcharge in 457 models.
- The what-if ran on the pre-release build, on swmm5-kw v1.3 without ENVELOPE, and was not repeated on v1.3.1. 400 sampled models give identical .out bytes on that build and on v0.1 (`results/transport_v01_equivalence.json`).
- Complexity (SWMM App Complexity Meter, analyzer 1.7.0, baseline HC-2026-11-10-h, HydroCouple = 100): see `results/complexity-transport.json` and the Doc tab.

## What this does not show
- Transport has no water level. Backwater, tailwater, reverse flow and pressure flow are outside it. Use DYNWAVE for those.
- Head-dependent objects get approximations: pump curves read a normal depth, regulators discharge free, outfall stages are ignored.
- Surcharge is stored at the upstream junction, never pressurized and never flooded. Nothing floods under TRANSPORT.
- F-T1: SWMM5 `circ_getAofS` returns aFull for psi >= 1 (`if (psi >= 1.0) return xsect->aFull;`), which gave a spurious 17.56 cfs outflow from 17.0 cfs. tranrout.c bisects there instead. Stock kinwave is unchanged.
- F-T2: SWMM5 takes external inflow at the start of a step, TRANS.FOR at the end. The harness shifts SWMM5 inflow one 60 s step earlier to compare.
- F-T3: sub-second routing steps are slow (pump_exam about 44 s against 9 s for KINWAVE, Qf/Qs up to 11.7).
- In the corpus, TRANSPORT lost water at floods in 196 models: 189 involve storage units, 7 TunnelMH copies were not traced.
- In the what-if, TRANSPORT crashed on 11 decks, KINWAVE on 9. The two extra are IO-01 NaN decks. v0.1 refuses them with ERROR 103, as KINWAVE does.
- OWA user models forced to TRANSPORT: user1, user3 and user4 run. user2 and user5 stop on ERROR 115 (adverse conduits).
- No person has reviewed the C changes line by line or rerun the SWMM4 comparisons independently.

## How to reproduce
1. Build SWMM 4.4H from SWMMEnablement/WCH_2004_SWMM44H with gfortran.
2. Build swmm5-transport natively (tools/kwmain.c driver, `KWTRANSPORT=1`).
3. `python3 tests/transport/harness.py` for the 11 cases, `tools/transport_null.py` for the null effect, `tools/transport_whatif.py` plus `tools/transport_summary.py` for the corpus.
4. In the page: Verify tab, "Run all in this browser".

## Credits and licenses
- EPA SWMM 5.2.4: US EPA, public domain.
- SWMM 4.4H: Wayne C. Huber's 2004 patch set (Oregon State University), CDM lineage.
- swmm5-kw v1.3.1 and swmm5-transport: Robert Dickinson, SWMM Enablement.
- @bjorn3/browser_wasi_shim 0.4.2: MIT or Apache-2.0.

## AI use
swmm5-transport was built with Claude, Anthropic's AI model, on 14 and 15 December 2026, and moved to swmm5-kw v1.3.1 on 24 December 2026, at the request and under the direction of Robert (Bob) Dickinson. He chose the problem and supplied the SWMM 4.4H source and the swmm5-kw engine it extends. Responsibility for the work is his. Claude read the Transport Fortran and wrote tranrout.c and its hooks. It built SWMM 4.4H, wrote the harness, the paired networks, the null-effect and corpus scripts, ran them, built the WebAssembly engine, and wrote this page, the Doc essay and this file. The checks are mechanical: step-by-step scoring against SWMM 4.4H's printed output, byte comparisons, and scripted corpus counts. No person has yet reviewed the C changes line by line.

## Changes
- `2026-12-24`: base engine moved from swmm5-kw v1.3 to v1.3.1 (ENVELOPE's inlet area on the rising limb). TRANSPORT results unchanged: 0 of 146 .out files differ from the previous build, SWMM 4.4H scores identical. wasm rebuilt.
- `app 2026-12-15`: first page. Three methods in one wasm, Verify, Corpus, About and Doc tabs, SI/US toggle.
- `engine 0.1 (2026-12-14)`: FLOW_ROUTING TRANSPORT on swmm5-kw v1.3 (commit 12b2c50).
