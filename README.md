# swmm5-transport

**EPA SWMM 5.2.4 with a fourth routing method, `FLOW_ROUTING TRANSPORT`: the SWMM4 Transport block's conduit solution, running inside SWMM5 with all of SWMM5's objects around it.**

SWMM4 had two routing blocks. EXTRAN solved the full dynamic wave. TRANSPORT solved a kinematic wave with three things of its own: a full flow corrected every step by the slope of the total head, a conduit that runs to its maximum normal flow and then surcharges, and surcharged water held at the upstream manhole until the pipe can take it. SWMM5 carried EXTRAN forward as DYNWAVE. Its KINWAVE kept Transport's continuity equation, weights 0.6 and 0.6, and dropped the rest. swmm5-transport puts the rest back.

Inside a conduit the routing is Transport's. Around it everything is SWMM5: storage units, dividers, pumps, weirs, orifices, outlets, control rules, water quality, LID, RDII, groundwater, the `.rpt` and the `.out`. Forks and directed loops run through the KW/SF extension (swmm5-kw v1.3.1, this engine's base), which is on by default under TRANSPORT. Dynamic wave, kinematic wave and steady flow are untouched.

| | |
|---|---|
| Base | swmm5-kw v1.3.1 ([SWMMBobSWMM6/swmm5-kw](https://github.com/SWMMBobSWMM6/swmm5-kw), main `3af4437`), which is EPA SWMM 5.2.4 plus the opt-in KW/SF extension; its README is kept as [README-KW.md](README-KW.md) |
| Change | one new file, `src/solver/tranrout.c`, and hooks in ten others: 12 files, 736 lines added, 2 removed. [`patch/kw-v1.3.1-to-transport-v0.1.patch`](patch/kw-v1.3.1-to-transport-v0.1.patch) is the whole change; applied to swmm5-kw main it reproduces `src/` exactly |
| Switch | `FLOW_ROUTING TRANSPORT` (stock EPA stops with ERROR 205), or `;;KW_OPTIONS ROUTING=TRANSPORT` in a KINWAVE file (stock EPA runs it as kinematic wave), or `swmm_setTransport(1)` / `KWTRANSPORT=1` |
| Reference | SWMM 4.4H (Huber's 2004 patch set, [SWMMEnablement/WCH_2004_SWMM44H](https://github.com/SWMMEnablement/WCH_2004_SWMM44H)), built with gfortran by its `build_swmm44h.sh` |
| Design and checks | [docs/TRANSPORT.md](docs/TRANSPORT.md) |

## Results

**Against SWMM 4.4H Transport.** Eleven networks were written both as SWMM4 Transport decks and as SWMM5 files from the same numbers: chains, a confluence, a cutoff divider, twin barrels, a box, a trapezoid, steep and flat pipes, flow below, at and above capacity. Every printed hydrograph has NSE 1.0000 against SWMM4, with peaks within 0.28% and volumes within 0.24%. Stock KINWAVE on the same files drops to NSE 0.9087, misses peaks by up to 11%, and loses 13% of the volume on the surcharge case. Where water is held, the surcharge bookkeeping matches SWMM4's too: 1.74E+04 ft³ peak stored at the first manhole in both. Table and method: [docs/TRANSPORT.md](docs/TRANSPORT.md#against-swmm-44h-transport-the-reference).

**Nothing else changes.** With Transport off, the `.out` and `.rpt` match swmm5-kw v1.3.1 byte for byte: 160 runs on 40 networks in four KW/SF settings, 0 differences. swmm5-kw with its options off is stock 5.2.4, so swmm5-transport with nothing switched on is stock 5.2.4.

**The corpus.** The test was 3,218 DYNWAVE models from the 1729 corpus, each forced to TRANSPORT. TRANSPORT finishes exactly the models the KW/SF extension finishes, 1,782, and stops on the same refusals; most of the rest have an adverse conduit. In the 1,009 models where DYNWAVE, KINWAVE and TRANSPORT all finished with flow to an outfall, TRANSPORT keeps routing continuity within 1% in 770 (KINWAVE 699, DYNWAVE 618). It floods in 75 models against KINWAVE's 394, and lands nearer dynamic wave on outfall volume but not on peaks. Details: [docs/TRANSPORT.md](docs/TRANSPORT.md#the-corpus-what-if).

**The base engine moved on 24 December 2026.** swmm5-kw v1.3.1 corrects one opt-in option, ENVELOPE: for an inflow between full flow and maximum flow it now takes the inlet area on the rising limb of Q(A), as TRANSPORT already did (finding F-T1). swmm5-transport took that change by itself, and TRANSPORT's own 736 lines are untouched. Old engine against new, 73 networks: with ENVELOPE off, 0 of 292 `.out` files differ; under TRANSPORT, with ENVELOPE off or on, 0 of 146; with ENVELOPE on under the KW/SF extension, 17 of 73 change, as they should. Against SWMM 4.4H every score in `results/transport_harness.json` came out the same. The corpus runs did not use ENVELOPE and were not repeated.

## The app

[`dist/swmm5-transport.html`](dist/swmm5-transport.html) is one self-contained page that runs a model three ways in one WebAssembly build of this engine: TRANSPORT, KINWAVE with the KW/SF extension, and DYNWAVE. It opens on the c3 surcharge case and shows the three runs side by side, with SWMM 4.4H's printed hydrograph for the eleven test networks. Drop your own `.inp` to run it the same way. The Verify tab reruns all eleven cases in the browser and scores them against SWMM4 (11 of 11 the same as the native build). The Doc tab carries the essay, also as [`dist/swmm5-transport-doc.docx`](dist/swmm5-transport-doc.docx); [`dist/swmm5-transport.md`](dist/swmm5-transport.md) is the technical summary for AI readers.

| Path | |
|---|---|
| `wasm/swmm524tr.wasm` | this engine for wasm32-wasi (clang 18), sha256 `dc4f5523…`, identical `.out` bytes to a native musl build in 292 of 292 runs (`tools/transport_wasm_check.js`) |
| `wasm/trengine.js` | the browser driver (`TREngine`), kwengine.js plus `transport` |
| `app/shell.html`, `app/tr_app.js` | the page |
| `app/data.py`, `app/figures.py`, `app/doc/essay.json` | data, figures and essay; `app/tr_build.py` writes the page, `app/docx.js` the .docx, `app/complexity.js` the complexity record |

`app/app.js` and `app/build.py` are still swmm5-kw's own app.

## The limits

Transport has no water level. A TRANSPORT run reads a normal-flow depth wherever SWMM5 needs a depth: pump curves, regulators, control rules. It ignores outfall stages, and it never runs a pipe backwards or under pressure. The report counts each of these in the model it is running. A surcharged junction keeps its water without limit, as Transport did, so nothing floods: a model that floods under dynamic wave holds the water under TRANSPORT and releases it later. Transport was written for routing steps of minutes; a dynamic-wave deck forced to TRANSPORT at 0.5 s steps runs slowly, and on flat pipes its head-slope correction can swing far. Use TRANSPORT to reproduce or screen Transport-era work, never where backwater or pressure decides the answer.

## Building and running

```sh
gcc -O2 -w -Isrc/solver -Isrc/solver/include src/solver/*.c tools/kwmain.c -lm -o trswmm
trswmm model.inp model.rpt model.out                        # FLOW_ROUTING TRANSPORT in the file
KWTRANSPORT=1 trswmm kw_model.inp m.rpt m.out               # route a KINWAVE file with Transport
python3 tests/transport/harness.py swmm44h.exe trswmm work/  # the SWMM4 comparison (needs a SWMM 4.4H build)
python3 tools/transport_null.py kwswmm trswmm null.json models tests   # null effect against swmm5-kw v1.3.1
python3 tools/transport_whatif.py trswmm CORPUS results/corpus_set.txt whatif.jsonl --exclude results/interface_models.txt
python3 tools/transport_summary.py whatif.jsonl summary.json
```

EPA's CMake build works unchanged and gives `runswmm` and `libswmm5`, with `swmm_setTransport` and `swmm_getTransportStats` exported.

## What is where

| Path | |
|---|---|
| `src/solver/tranrout.c` | the Transport conduit step, its settings, report block and statistics |
| `tests/transport/` | `harness.py` and the eleven networks, each as a SWMM4 deck and three SWMM5 files |
| `results/transport_*` | harness, null-effect and corpus records |
| `docs/TRANSPORT.md` | design, Transport's code beside the C, verification, findings, open decisions |
| `patch/kw-v1.3.1-to-transport-v0.1.patch` | the change against swmm5-kw v1.3.1 |
| everything else | swmm5-kw v1.3.1 as published (see README-KW.md) |

## AI use

swmm5-transport was built with Claude, Anthropic's AI model, in December 2026, at the request and under the direction of Robert (Bob) Dickinson. He chose the problem and supplied the SWMM 4.4H source and the swmm5-kw engine that this one extends. Claude read the Transport Fortran, then wrote `tranrout.c` and its hooks, the SWMM4 build, the test harness and networks, and the null-effect and corpus scripts. It ran all of them and wrote this README and docs/TRANSPORT.md. The checks are mechanical: hydrographs scored step by step against SWMM 4.4H's printed output, a byte comparison against swmm5-kw v1.3.1, and the corpus runs. On 24 December 2026, at Bob's request, Claude moved the engine to swmm5-kw v1.3.1, rebuilt the wasm and the page, and reran the checks except the corpus. No person has yet reviewed the C changes line by line. Bob is responsible for what is published.
