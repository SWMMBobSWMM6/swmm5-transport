# swmm5-kw

**EPA SWMM 5.2.4 whose kinematic wave and steady flow split junctions and run directed loops, and change nothing else.**

Stock SWMM routes KINWAVE and STEADY in one upstream-to-downstream pass, so it needs a tree: a junction with two outlets stops the run with ERROR 133, a directed loop with ERROR 131, and a weir, orifice or outlet leaving a junction with ERROR 139. swmm5-kw lifts all three. A split junction shares its outflow among its outlets by one of three rules, a junction with a weir, orifice or outlet by one water level and SWMM5's own regulator equations, and a loop is iterated within each routing step until the flow coming back around settles. An adverse conduit stays refused (ERROR 115) unless you ask for it to be reversed the way dynamic wave reverses it. Version 1.3 adds eleven more options, each opt-in, among them a kinematic wave that conserves water exactly, and a comment line, `;;KW_OPTIONS`, by which a file can turn all of it on while stock EPA SWMM reads the line as a comment. Dynamic wave is untouched. Every feature is **off by default**, and with them off the engine is stock 5.2.4 byte for byte, refusals included.

| | |
|---|---|
| Base | EPA SWMM 5.2.4, [USEPA/Stormwater-Management-Model](https://github.com/USEPA/Stormwater-Management-Model/tree/v5.2.4) tag `v5.2.4` (commit 7952ca8), imported unchanged as this repository's first commit, `4cbd1eb` |
| Change | the second commit, `5c6c060`: one new file (`src/solver/kwmod.c`) and edits to six, 622 lines added (587 not blank), 4 removed. `git diff 4cbd1eb 5c6c060` is the whole extension; [`patch/swmm524-kw.patch`](patch/swmm524-kw.patch) is the same change as a file |
| Version | **v1.3.1** (15 December 2026): ENVELOPE's inlet area now lies on the rising limb, as its comment always said ([What changed in v1.3.1](#what-changed-in-v131)); with ENVELOPE off it writes v1.3's bytes. **v1.3** (4 December 2026): eleven opt-in options and the `;;KW_OPTIONS` line; see [What changed in v1.3](#what-changed-in-v13). With no v1.3 option set it writes v1.2's bytes on 828 of 830 run pairs on 29 networks; the other two are the same run, OWA user2 under STEADY with AREA, loops and reversal, where the v1.2.1 AREA fix applies (v1.2 left up to 796 cfs at a junction). v1.2 (the same day): weirs, orifices and outlets may leave a junction, and adverse conduits can be reversed on request ([What changed in v1.2](#what-changed-in-v12)). v1.1 (31 October 2026) fixed two allocation defects in v1 ([Defects fixed in v1.1](#defects-fixed-in-v11)). [`patch/kw-v1-to-v1.1.patch`](patch/kw-v1-to-v1.1.patch), [`patch/kw-v1.1-to-v1.2.patch`](patch/kw-v1.1-to-v1.2.patch) and [`patch/kw-v1.2-to-v1.3.patch`](patch/kw-v1.2-to-v1.3.patch) are those changes alone ([`patch/kw-v1.2-to-v1.2.1.patch`](patch/kw-v1.2-to-v1.2.1.patch) is the AREA fix by itself); [`patch/kw-v1.3-to-v1.3.1.patch`](patch/kw-v1.3-to-v1.3.1.patch) is the ENVELOPE fix alone; `patch/swmm524-kw.patch` is v1.3.1 against pristine 5.2.4 (11 files, 1,758 lines added, 12 removed). |
| API | `swmm_setKwOptions(split, loop)`, from v1.2 `swmm_setKwReverse(reverse)`, from v1.3 `swmm_setKwFeatures(bits)` and `swmm_setKwFlat(length, slope)`, before `swmm_open` (or before `swmm_start`, as in v1.2); `swmm_getKwStats(double v[10])` and, from v1.3, `swmm_getKwStatsEx(double* v, int n)` after `swmm_end`. The command-line driver reads `KWSPLIT`, `KWLOOP`, `KWREVERSE`, `KWFEATURES` and `KWFLAT`. A file may say the same in a `;;KW_OPTIONS` comment line in `[OPTIONS]`; what the caller sets wins |
| Gates | see [Results](#results) |
| WebAssembly | [`wasm/swmm524kw.wasm`](wasm/) (the extension) and `wasm/swmm524.wasm` (stock), wasm32-wasi reactors, rebuilt byte for byte by `tools/build.sh`; [`wasm/kwengine.js`](wasm/kwengine.js) runs either in a browser or Node |
| App | [`dist/swmm5-kw.html`](dist/swmm5-kw.html): one file, stock EPA and swmm5-kw side by side with a dynamic-wave reference, the gates runnable in the browser, and a Doc tab (the essay is also [`dist/swmm5-kw-doc.docx`](dist/swmm5-kw-doc.docx)). Built by `app/build.py` |

## Why

Real systems have forks: relief sewers, twin barrels, a storm drain that parts around a building. Stock SWMM's answer under kinematic wave is a DIVIDER node with a rule you supply (CUTOFF, OVERFLOW, TABULAR or WEIR). swmm5-kw computes the division from the outlets' own hydraulics instead, so a forked network can be screened with kinematic wave or steady flow without hand-made divider curves, and a looped one can be run at all.

## What it does

**Split junctions.** A junction whose outlets are all ordinary conduits (no pump or DUMMY link) gets its outflow allocated once per sweep, all outlets together:

* **HEAD** (split mode 1): the one water level *y* at which `Σ min(cap_k, barrels·β·S(A(y − offset_k)))` equals the inflow, found by bisection. Each outlet is capped at its full-flow capacity; excess stays at the node, as kinematic wave already does for one full pipe.
* **CAPACITY** (2): in proportion to full-flow capacity.
* **AREA** (3): in proportion to last step's flow area.

Storage units and dividers keep their stock rules.

**Weirs, orifices and outlets leaving a junction (v1.2).** A junction whose outlets include weirs, orifices or outlet links, alone or beside conduits, is allocated by one water level *y* in every split mode: each conduit takes its normal flow at *y* minus its offset, capped at capacity, and each regulator what SWMM5's own equation gives at that level with free discharge, the way kinematic wave already treats a regulator leaving a storage unit. The level may rise to the node's full depth plus its surcharge depth; beyond that the rest floods. A pump among the outlets still gives ERROR 133.

**Adverse conduits (v1.2, opt-in).** With `swmm_setKwReverse(1)` (`KWREVERSE=1`), a conduit drawn uphill is reversed before routing exactly as SWMM5 reverses it for dynamic wave: its ends swap, its slope becomes positive, and its flow is reported negative in the direction it was drawn. Under kinematic wave it then carries water only from its lower end. Off by default: ERROR 115 stands.

**Directed loops.** `toposort.c` breaks a cycle instead of stopping (fewest unsorted inflows, then most inflows already sorted, then smallest ID, so file order never decides) and flags the loop-closing links. Each routing step, the engine snapshots its state, guesses each loop-closing link's outflow from the previous step, sweeps, and repeats from the snapshot until the guesses settle (at most 60 sweeps, under-relaxed from sweep 20), then books any remainder to the receiving node so continuity is exact.

Full detail and the code map: [docs/DESIGN.md](docs/DESIGN.md).

## The limit that matters

Kinematic wave cannot run a pipe backwards, cannot surcharge it, and has no backwater. HEAD is an allocation at normal depth, not a water surface. In a split that mostly shows as a small difference: dynamic wave pushes a full pipe past its gravity capacity under pressure. In a loop it can be a different answer altogether: in both shipped loop networks, dynamic wave runs the relief pipe **backwards** as a second path downstream, and kinematic wave, whose links can only flow the way they are drawn, sends water the other way round. A kinematic-wave loop is honest only where the ground fixes the direction of every pipe in it. Treat loop results as screening, never design.

## Results

<!-- RESULTS -->
Written by `tools/update_readme.py` from `results/`; the app's Verify tab and the Doc essay read the same files.

**Shipped test networks** (`python3 tools/gates.py build/kw`, 2026-12-15):

| Gate | Result | |
|---|---|---|
| Null effect: networks with nothing to split or loop, modes 0/0, 1/1, 2/1, 3/1 against stock | 32 runs on 8 networks, 0 differences (.out bytes, .rpt bar clock lines) | pass |
| Stock refusals: options off reproduce stock's ERROR 133 / 131; options on run the network | 14 cases (ERROR 133: 10, ERROR 131: 4), KINWAVE and STEADY, all as expected | pass |
| Order independence: [JUNCTIONS] and [CONDUITS] shuffled, 3 seeds, HEAD + loops | 7 of 7 networks: link peaks and continuity identical | pass |
| Outlet count and position: one junction with 63, 64, 65, 66 and 130 outlets, a 0.1 cfs-limited outlet first, 64th, 65th and last, three rules, KINWAVE and STEADY | 90 runs: largest allocation gap 1.1e-13 cfs, no flooding, outflow volume the same wherever the limited outlet sits | pass |
| Fan-out: 64, 65, 66 and 130 outlets from one junction, one capped by a flow limit and moved through the list, three rules, KINWAVE and STEADY | 78 runs, 0 failures: largest allocation gap 1.2e-13 cfs, no flooding, outlet peaks unchanged by position (largest change 0 cfs) | pass |
| Regulators and adverse conduits (v1.2): 6 networks with weirs, an orifice and an outlet leaving a junction, and one conduit drawn uphill; refusals, conservation, all three rules, order, the split recomputed in Python, the reversed conduit against the same chain drawn downhill in stock 5.2.4 | 72 checks, 0 failures; 255 periods split independently in Python, largest difference 2e-06 cfs; reversed chain identical to stock with the flow sign flipped | pass |
| Conservation: largest gap between flow allocated and flow available at any split junction, any step, three rules | 6e-14 cfs over 21 runs | pass |
| WebAssembly: swmm524kw.wasm against a native musl build, every network (test and regulator networks), every mode including reversal | 115 of 115 .out files byte-identical | pass |
| WebAssembly: swmm524.wasm (stock) against native musl stock | 23 of 23 .out files byte-identical | pass |
| Reproducible build: swmm524kw.wasm rebuilt by tools/build.sh | byte-identical to wasm/swmm524kw.wasm | pass |
| Reproducible build: swmm524.wasm rebuilt by tools/build.sh | byte-identical to wasm/swmm524.wasm | pass |
| Patch: patch/swmm524-kw.patch on pristine EPA v5.2.4 reproduces src/ | src/ = pristine v5.2.4 + patch, byte for byte (11 files) | pass |
| v1.3: every option off (KWFEATURES=0 given) against no v1.3 setting at all | 46 run pairs, 0 .out differences | pass |
| v1.3: a ;;KW_OPTIONS SPLIT=HEAD LOOP=ON line in [OPTIONS] | file alone runs (same .out as KWSPLIT=1 KWLOOP=1); KWSPLIT=0 from the caller wins (ERROR 133); stock EPA reads it as a comment (same .out and errors as without it) | pass |
| v1.3: LOOP_SCOPE on four loop networks | 4 of 4 .out files byte-identical to full sweeps | pass |
| v1.3: STRICT_KW + KW_STORAGE, routing continuity on every kinematic-wave test network (stock 5.2.4 reaches -10.18%) | 20 networks, largest \|error\| 0.003% | pass |
| v1.2.1 fix: AREA with an outlet of zero flow area left open (overflow pipe reopened by a control rule; v1.2 strands 14.8 cfs and floods 3.718 ac-ft) | flooding HEAD 0.402, CAPACITY 0.402, AREA 0.402 ac-ft (the 40 closed minutes); largest allocation gap 3.6e-15 cfs | pass |
| v1.3: options in WebAssembly against native musl (seven networks, every option at least once) | 7 of 7 .out files byte-identical | pass |

**Corpus** ([SWMMBobSWMM6/1729-SWMM5-Models-2030](https://github.com/SWMMBobSWMM6/1729-SWMM5-Models-2030) at 9ee63bd, the 3,759-model set swmm5-rust was gated on; `tools/corpus_gate.py`, 8,747 engine runs):

| Pass | Modes run through swmm5-kw | Models | Identical to stock | Refused by stock, run by swmm5-kw | Stock crashes, same crash | Different | Inconclusive |
|---|---|---|---|---|---|---|---|
| KINWAVE and STEADY | 00, 11, 21, 31 | 357 | 352 | 1 | 3 | 0 | 1 |
| DYNWAVE (and unrecognised routing) | 11 | 3,239 | 3,226 | 0 | 7 | 0 | 6 |
| Models sharing interface files, run one at a time | 00, 11 | 163 | 159 | 0 | 0 | 0 | 4 |
| **All** | | **3,759** | **3,737** | **1** | **10** | **0** | **11** |

"Identical" means the `.out` file byte for byte and the `.rpt` byte for byte after removing the three wall-clock lines, in every mode listed. Modes: 00 extension off, 11 HEAD + loops, 21 CAPACITY + loops, 31 AREA + loops. "Stock crashes": OpenSWMM 2026 code-review decks on which EPA 5.2.4 itself dies with a signal; swmm5-kw dies at the same point with the same partial output.
Refused by stock and run by swmm5-kw: `NCIMM_ROUTING/water.inp` (stock ERROR 131; swmm5-kw routing continuity -2.167% with HEAD).
Inconclusive: `OpenSWMM_Code_Review_2026/4-io/IO-02-time-options-accept-nan-inf-huge/IO-02_end-time-1e30.inp` (stock and swmm5-kw both reached the 2 GiB file-size cap; the first 2,147,483,648 bytes of their .out files are identical); `NCIMM_Training/EPA-5.1.013-InfilTrench/infiltration5_longerm.inp` (stock and swmm5-kw both reached the 2 GiB file-size cap; the first 2,147,483,648 bytes of their .out files are identical); `SWMM5_NCIMM/1220_Nodes.inp` (stock run hit the time cap); `SWMM5_NCIMM/4190_Nodes.inp` (stock run hit the time cap); `SWMM5_NCIMM/669_Subs_4500_Nodes.inp` (stock run hit the time cap); `SWMM5_NCIMM/indy_small.inp` (stock run hit the time cap); `Simon_EPA/Session38_100_Control_Rules.inp` (stock run hit the time cap); `z1000Years/1000yearSimulation_Case6.inp` (stock and swmm5-kw both reached the 2 GiB file-size cap; the first 2,147,483,648 bytes of their .out files are identical); `z1000Years/1000yearSimulation_Case1.inp` (stock and swmm5-kw both reached the 2 GiB file-size cap; the first 2,147,483,648 bytes of their .out files are identical); `z1000Years/1000yearSimulation_Case0.inp` (stock and swmm5-kw both reached the 2 GiB file-size cap; the first 2,147,483,648 bytes of their .out files are identical); `z1000Years/1000yearSimulation_Case0_wq.inp` (stock and swmm5-kw both reached the 2 GiB file-size cap; the first 2,147,483,648 bytes of their .out files are identical).

**What-if: every DYNWAVE corpus model switched to KINWAVE** (`tools/corpus_gate.py --force-routing KINWAVE --modes 11,21,31,111`, interface-file models left out; rules HEAD, CAPACITY, AREA, loops iterated; mode 111 is HEAD with adverse conduits reversed). Not how these models were built; it measures how often a real network has a fork, a loop, a regulator leaving a manhole or a conduit drawn uphill. The 1,799 models stock refuses were rerun on engine v1.2 (4 December 2026); the 1,412 it runs cannot reach the v1.2 code.

| | Models |
|---|---|
| Switched to KINWAVE | 3,218 |
| Stock runs it | 1,412 (swmm5-kw identical in 1,412, different in 0) |
| Stock stops on another input check (not a fork, loop, regulator or adverse slope) | 339 (swmm5-kw gives the same report) |
| Stock refuses with ERROR 133, 131, 139 or 115 | 1,460 (133 in 731, 131 in 192, 139 in 443, 115 in 971; a model can have several) |
| ... and swmm5-kw runs it to the end, adverse conduits refused | 371 (per network, a median of 1 split junction and 0 loop-closing links, at most 26 and 11; routing continuity error beyond ±1% in 110) |
| ... and swmm5-kw runs it to the end with adverse conduits reversed | 1,150 |
| ... and swmm5-kw still stops, reversal on | 310 (ERROR 141 ×221, ERROR 133 ×91, ERROR 139 ×7, ERROR 107 ×2, time cap ×1) |
| Inconclusive or stock crashes | 7 |

Still refused with reversal on: ERROR 141 (an outfall with more than one connection), ERROR 133 where a fork has a pump among its outlets, ERROR 139 where a regulator leaves a divider or a junction that also has a pump, ERROR 107, and one run at the 120 s cap. The v1.1 networks among the rerun models (those v1.1 already routed) give the same continuity and run statistics in all three rules under v1.2.

In the v1.1 pass (the 234 networks it routed), the 30 largest continuity errors among the switched models, traced with `tools/conduit_balance.sh` (`results/whatif_outliers.json`): 18 make water in conduits pinned at capacity (finding 1), 11 in flat conduits that never fill (finding 3), 1 fails under stock DYNWAVE as well, 0 not attributed. Three were made into trees and run through stock 5.2.4 (`results/tree_tests.md`).

Engine v1 against v1.1 on the 234 switched networks swmm5-kw routes (`tools/version_check.py`, `results/version_check.json`): output changed under HEAD in 20 (20 of them where v1's allocation gap closed), under CAPACITY in 0 and under AREA in 0. The largest allocation gap in any rule went from 1.48e-06 cfs (v1) to 1.8e-12 cfs (v1.1); in the networks whose output changed it is now at most 2.2e-16 cfs, and every network whose output did not change has the same gap in both versions. See [Defects fixed in v1.1](#defects-fixed-in-v11).

**OWA's user1 to user5 against stock 5.2.4** (`tools/owa_user_check.py`, `results/owa_user.json`, networks in `tests/owa_user/`): 19 checks, 0 failures. Under their own DYNWAVE routing swmm5-kw gives stock's `.out` and `.rpt` in five option settings; switched to KINWAVE or STEADY with the options off it is stock byte for byte, refusals included; where stock routes the switched network, swmm5-kw with split and loops on gives the same `.out`. Below, each KINWAVE run against stock 5.2.4 dynamic wave on the original file (outflow at the outfalls, peak of the summed outfall inflow; user1 and user3 are CMS files, converted):

| Network | Stock 5.2.4 DYNWAVE | Stock 5.2.4 KINWAVE | swmm5-kw KINWAVE, HEAD + loops | swmm5-kw KINWAVE, HEAD + loops + reversal |
|---|---|---|---|---|
| `user1.inp` | 25.4 ac-ft, peak 464 cfs | 22.5 ac-ft (-11.5%), peak 376 cfs (-18.8%), continuity -2.33% | 22.5 ac-ft (-11.5%), peak 376 cfs (-18.8%), continuity -2.33% | 22.5 ac-ft (-11.5%), peak 376 cfs (-18.8%), continuity -2.33% |
| `user2.inp` | 572.8 ac-ft, peak 1,592 cfs | ERROR 115, 133, 139 | ERROR 115 | 284.2 ac-ft (-50.4%), peak 1,569 cfs (-1.5%), continuity +15.41% |
| `user3.inp` | 187.9 ac-ft, peak 1,607 cfs | 123.5 ac-ft (-34.2%), peak 760 cfs (-52.7%), continuity -2.65% | 123.5 ac-ft (-34.2%), peak 760 cfs (-52.7%), continuity -2.65% | 123.5 ac-ft (-34.2%), peak 760 cfs (-52.7%), continuity -2.65% |
| `user4.inp` | 31.1 ac-ft, peak 170 cfs | ERROR 133 | 29.5 ac-ft (-5.2%), peak 143 cfs (-16.3%), continuity +0.23% | 29.5 ac-ft (-5.2%), peak 143 cfs (-16.3%), continuity +0.23% |
| `user5.inp` | 224.0 ac-ft, peak 1,312 cfs | ERROR 115, 133, 139 | ERROR 115 | 285.6 ac-ft (+27.5%), peak 2,653 cfs (+102.3%), continuity -0.51% |

Kinematic wave has no backwater, surcharge or ponding storage, so it passes more of user5's storm out by the end of the run and sheds the peaks dynamic wave attenuates; user2's loss is stock 5.2.4 at its small storage units (finding 4); user1 and user3 are stock kinematic wave throughout. STEADY and the CAPACITY and AREA rules are in the JSON.

**Split against dynamic wave** (`split.inp`, 20 cfs into a 3.0 ft and a 1.5 ft outlet, at the moment the total outflow peaks; `tools/figure_runs.py`):

| Routing and rule | 3.0 ft pipe | 1.5 ft pipe | Routing continuity |
|---|---|---|---|
| DYNWAVE (stock) | 14.27 cfs (71.3%) | 5.73 cfs (28.7%) | -0.002% |
| KINWAVE, HEAD | 14.78 cfs (73.8%) | 5.25 cfs (26.2%) | 0.131% |
| STEADY, HEAD | 14.75 cfs (73.7%) | 5.25 cfs (26.3%) | 0.000% |
| KINWAVE, CAPACITY | 17.31 cfs (86.4%) | 2.73 cfs (13.6%) | 0.135% |
| KINWAVE, AREA | 14.78 cfs (73.8%) | 5.25 cfs (26.2%) | 0.120% |
<!-- /RESULTS -->

The full verification record, with what each gate proves and how to rerun it: [docs/VERIFICATION.md](docs/VERIFICATION.md).

## Four findings about stock 5.2.4

All four appear in unmodified EPA 5.2.4 on networks with nothing to split or loop ([docs/FINDINGS.md](docs/FINDINGS.md)):

1. **Kinematic wave makes water at and just above pipe capacity.** On the three-pipe chain, routing continuity is about 0.1% below the 33.35 cfs capacity, grows to **−10.18% at 37.5 cfs**, and drops back to −0.48% at 38 cfs. (Negative means more water reported leaving than entered.) On a corpus model switched to KINWAVE and made into a tree, stock reports **−10,069%**: one conduit at capacity for every step delivers 39.6 million ft³ more than it receives. Cause, found in v1.3: the conduit's continuity equation is solved with the whole inflow offered, and the conduit is then credited with full flow only. v1.3's STRICT_KW gives 0.000% at every inflow from 20 to 46 cfs.
2. **Kinematic wave results depend on the maths library.** glibc and musl builds of the same source agree for 241 minutes of the 30 cfs chain, then differ by up to about 2%. Dynamic wave and steady flow are identical under both. The wasm engines match musl.
3. **Kinematic wave makes water in flat channels.** One flat 1,000 ft trapezoidal channel at 0.03 cfs reports a routing continuity error of −11.0% in a day (EPA's WARNING 04 case); with a 1 ft fall, −1.2%. Cause, found in v1.3: on the conduit's first wet step the inlet area, set from the inflow by normal flow, holds more water than one step brings; the solver finds no root, sets the outflow to zero and keeps the area, and the difference (285.4 ft³ here, the whole error) is made. STRICT_KW gives 0.000% in all nine flat-channel cases. A single 20,000 ft pipe shows the same thing at length: −85.5% after two hours. Findings 1 and 3 account for 29 of the 30 largest continuity errors in the what-if pass above; the 30th is a deck that fails under stock dynamic wave too.
4. **Kinematic wave loses water at a storage unit with a small plan area.** One 43.56 ft² storage unit draining by one 4 ft pipe, 50 cfs for two hours: routing continuity **+25.0%** (water lost); 300 cfs: +1.9% ([`tests/findings/f4_small_storage.inp`](tests/findings/f4_small_storage.inp)). 25 of the 28 storage units in OWA's `user2.inp` start at that plan area; made into a tree so stock 5.2.4 routes it under KINWAVE, it loses 19.45%, and swmm5-kw's +15.4% on the full network comes from the same place.

## Corrections to the September 2026 write-up

Up to v1 the engine was the same binary as on 29 September 2026 (the wasm's SHA-256 did not change until v1.1). Rerunning everything for this repository corrected four things the September write-up (by Claude) said about it:

1. **The relief loop.** It compared R1's 0.51 cfs under swmm5-kw with 3.34 cfs under dynamic wave and called both recirculation. Under dynamic wave R1 runs backwards (J1 → J3) all storm; the 3.34 cfs is flow the other way. See [The limit that matters](#the-limit-that-matters).
2. **The continuity finding.** It sampled three inflows and reported −1.6% at 34 cfs as the problem. A sweep finds −10.2% at 37.5 cfs.
3. **The split table.** It listed HEAD on `split.inp` as 14.78 and 5.66 cfs (72.3%). Today's runs give 14.78 and 5.49 cfs as the peaks under HEAD (5.66 is AREA's), and the 1.5 ft pipe sits at its 5.25 cfs capacity through the plateau under both. The table above shows flows at the moment of peak total outflow, which avoids the brief peaks at the plateau's ends.
4. **"Allocations never create water."** True on every shipped network (largest gap 7.1e-15 cfs), not in general: v1's HEAD could hand out up to 1.48e-6 cfs more than arrived on 20 corpus networks switched to KINWAVE. Fixed in v1.1, below.

## Defects fixed in v1.1

Both were in v1 (`5c6c060`); v1.1 fixes both, on Bob's decision of 31 October 2026. The full account, with the code, is in [docs/DESIGN.md](docs/DESIGN.md).

1. **CAPACITY and AREA lost capped outlets past the 64th.** Found by an outside review of the app on 31 October 2026. The water-filling loop kept its flags in a fixed array, and every use was guarded:

   ```c
   char done[64];
   ...
   if ( AllocQ[L] > cap ) { AllocQ[L] = cap; if ( idx < 64 ) done[idx] = 1; capped = 1; }
   ```

   An outlet past the 64th that hit its cap was clipped and forgotten, so part of the inflow stayed at the junction and flooded it, and the result depended on where the outlet sat in the file. One junction with 65 one-foot outlets and the 65th limited to 0.1 cfs left 0.040 cfs behind under AREA and flooded for 2.67 hours. v1.1 keeps one flag per outlet with no limit. New gate: "Outlet count and position" in `tools/gates.py` (63 to 130 outlets, the limited outlet in every position, all three rules); it fails 16 cases on v1 and passes 90 of 90 on v1.1. No corpus network reached it.
2. **HEAD could hand out slightly more than arrived** (up to 1.48e-6 cfs, on 20 corpus networks switched to KINWAVE), when the bisection, whose tolerance scales with the junction's total capacity, stopped just past a small outlet's cap and the capped outlets alone exceeded the inflow:

   ```c
   if ( fabs(f) <= 1.0e-10 * capSum ) break;
   ...
   if ( sumFree > 0.0 && qT > sumCapped )
   ```

   v1.1 adds the missing branch: when the capped outlets alone exceed the inflow, every outlet scales down to it.

The same review found five ways the app could misreport a run, all fixed in `dist/swmm5-kw.html`: results stayed on screen, and the CSV export took the new model's name, after the model picker changed; a stopped run got a success verdict; a run with no periods exported `-Infinity` peaks; a link that ran backwards showed a peak of 0; and hydrographs were drawn one report step early. The page now carries each run's model and settings with its results and marks them out of date when the inputs change, lets completion decide the verdict, leaves missing values blank, shows signed peaks with maximum, minimum and a backwards-flow flag, and plots each period at its recorded time. `tools/app_check.js` replays all five in a browser. [lessons/a-result-carries-its-run.md](lessons/a-result-carries-its-run.md), [lessons/test-every-mode-past-every-limit.md](lessons/test-every-mode-past-every-limit.md).

## What changed in v1.2

On 4 December 2026 OWA's `user2.inp` and `user5.inp`, switched to KINWAVE, were still refused by v1.1. Every refusal came from the KW/SF layout check in `flowrout.c`, which read:

```c
          default:
            if ( Node[j].degree > 1 )
            {
                if ( kwmod_canSplit(j) ) kwmod_markSplitNode(j);
                else report_writeErrorMsg(ERR_MULTI_OUTLET, Node[j].ID);
            }
...
          case CONDUIT:
              if ( Conduit[Link[j].subIndex].slope < 0.0 &&
                   Link[j].xsect.type != DUMMY )
              {
                  report_writeErrorMsg(ERR_SLOPE, Link[j].ID);
              }
              break;
          case ORIFICE:
          case WEIR:
          case OUTLET:
            if ( Node[Link[j].node1].type != STORAGE )
            {
                report_writeErrorMsg(ERR_REGULATOR, Link[j].ID);
            }
```

with `kwmod_canSplit` turning down any junction that had a weir among its outlets (`if ( Link[L].type != CONDUIT ) return 0;`). ERROR 133 at `TW07010` (user2) and `1127` (user5) was that line; ERROR 139 for `WEIR11@TW07010-TW01250` and for `WEIR1` to `WEIR3` was stock's rule that a regulator must leave a storage unit; ERROR 115 for `TW01210`, `TW01230` and `704chan` was adverse slope.

v1.2 lets a junction split among conduits, weirs, orifices and outlets using SWMM5's own regulator equations, keeps adverse slopes refused, and adds an opt-in switch that reverses adverse conduits as dynamic wave does, flow reported negative in the drawn direction. With split and loops on, user2 and user5 now stop only on ERROR 115; with reversal on, both run to the end (table under [Results](#results)). Every network v1.1 routed gives the same bytes in v1.2. Design: [docs/DESIGN.md](docs/DESIGN.md); decisions still Bob's: [docs/DECISIONS.md](docs/DECISIONS.md).

## What changed in v1.3.1

On 15 December 2026 the Lean work on swmm5-transport (SWMMBobSWMM6/swmm5-transport-lean, finding F-T1) showed that SWMM5's area-from-section-factor is not an inverse above full flow, and that ENVELOPE relies on it being one. Bob asked for ENVELOPE to be fixed first. This is the code as it was, in `kinwave.c`:

```c
    // --- ENVELOPE: inlet area on the rising limb of S(A), up to its peak
    if ( KwFeatures & KWF_ENVELOPE )
    {
        if ( qin >= Beta1 * pXsect->sMax ) ain = xsect_getAmax(pXsect) / Afull;
        else ain = xsect_getAofS(pXsect, qin/Beta1) / Afull;
        if ( ain > 1.0 ) ain = 1.0;
    }
```

The comment asks for the rising limb. For a section factor between full and maximum, `xsect_getAofS` returns the other one. EPA's code says so in three places: `circ_getAofS` has `if (psi >= 1.0) return xsect->aFull;`; `invLookup`, used by the tabulated shapes, "searches only the interval above the maximum"; and `generic_getAofS` will "bracket A between aFull and aMax". So with ENVELOPE on, an inflow between full flow and the peak got the full area, or one past the peak, never the rising-limb area. `tools/envelope_shapes.c` measures it at the midpoint of that band (A/Afull):

| Shape | sMax/sFull | v1.3 inlet area | Rising-limb area (v1.3.1) |
|---|---|---|---|
| CIRCULAR | 1.080 | 1.0000 | 0.9154 |
| FORCE_MAIN | 1.070 | 1.0000 | 0.9102 |
| EGG | 1.065 | 0.9600 | 0.9186 |
| HORSESHOE | 1.077 | 0.9600 | 0.9186 |
| BASKETHANDLE | 1.061 | 0.9600 | 0.8980 |
| RECT_CLOSED | 1.167 | 0.9850 | 0.9132 |
| RECT_ROUND | 1.206 | 0.9900 | 0.9105 |

The other closed shapes with a peak above full (GOTHIC, CATENARY, SEMIELLIPTICAL, SEMICIRCULAR, MODBASKETHANDLE, FILLED_CIRCULAR) behave the same way; HORIZ_ELLIPSE, VERT_ELLIPSE and ARCH have no peak above full and are not affected. The extra area is water the step stores that no inflow brought, and it comes back out as flow. On the chain with 33.5 cfs held (full flow 33.35 cfs), v1.3's ENVELOPE sent **35.69 cfs** out of the outfall, 6.5% more than ever went in.

The fix, in `kinwave.c`, with a new `kwmod_risingAofS()` in `kwmod.c` that bisects on `[0, aMax]`, where the section factor rises (the method tranrout.c uses, and `AofS.iter_keeps` in swmm5-transport-lean proves every halving keeps its bracket):

```c
        if ( qin >= Beta1 * pXsect->sMax ) ain = xsect_getAmax(pXsect) / Afull;
        else if ( qin/Beta1 > pXsect->sFull ) ain = kwmod_risingAofS(pXsect, qin/Beta1) / Afull;
        else ain = xsect_getAofS(pXsect, qin/Beta1) / Afull;
```

Below full flow nothing changes, and with ENVELOPE off nothing changes at all. The report block now says `KW/SF extension v1.3.1`.

| Check | Result |
|---|---|
| `kwmod_risingAofS` against an independent 200-halving bisection, 13 shapes, three points each | largest difference 2.8e-11 of the full area |
| ENVELOPE off: v1.3 against v1.3.1, every network in `models/` and `tests/`, modes 0/0, 1/1, 2/1, 3/1, with no option and four sets of the other ten | 800 runs on 40 networks, 0 `.out` differences |
| ENVELOPE on: which networks change | 14 of 80 runs (40 networks, modes 1/1 and 0/0) change: chain34, chain40, split.inp, loop.inp, adverse_fixed, area_gate, area_reopened, inlet_steep, loop_tree, split_pragma and split_pragma_bad, all with inflows between full and peak flow; routing continuity moves by at most 0.078 points (inlet_steep 0.277% → 0.199%) |
| The chain, outfall peak with ENVELOPE (`tools/v13_features.py`) | 33.5 cfs held: 35.69 → 33.56 cfs; 34.0: 35.50 → 34.07; 34.5: 35.13 → 34.55; 37.5: 36.02 → 36.05 (stock 36.08, with water made) |
| `split.inp`, 3 ft pipe's share at the peak with ENVELOPE | 71.68%, unchanged (the junction's split never used the inverse) |
| SWMM 4.4H's printed hydrographs, swmm5-transport's eleven cases, KINWAVE with ENVELOPE (`tools/envelope_swmm4.py`, worst conduit) | c2 (inflow between full and peak) peak +2.80% → +0.82%, NSE 0.9995 → 1.0000; c6 box +12.59% → +1.10%; c10 twin barrels +4.92% → +0.95%; c9 +1.32% → +0.08%; the seven cases whose inflow never enters the band unchanged |
| Every gate (`tools/gates.py`) | 18 of 18 pass, among them wasm against native musl 115 of 115 and the patch reproducing `src/`; a second clean build reproduces the new `wasm/swmm524kw.wasm` byte for byte (sha256 `7b2ef97a…`) |

[`patch/kw-v1.3-to-v1.3.1.patch`](patch/kw-v1.3-to-v1.3.1.patch) is the change alone; `patch/swmm524-kw.patch` is now v1.3.1 against pristine 5.2.4.

## What changed in v1.3

On 4 December 2026 Bob passed on an outside list of five upgrades (written against v1.1) and asked for them to be made. He chose that every new behaviour be opt-in, that a screening mode for adverse conduits be added, and that a comment line settle how a file asks for the extension. v1.3 is the result: eleven options, each one bit of `swmm_setKwFeatures` (or a name in `KWFEATURES`), and the `;;KW_OPTIONS` line. With none of them set, v1.3 writes v1.2's bytes. Full design and the measurements: [docs/DESIGN.md](docs/DESIGN.md#v13-eleven-options-each-opt-in-and-the-kw_options-line-4-december-2026).

| Option | What it does | Measured |
|---|---|---|
| `STRICT_KW` | closes kinematic wave's own mass balance in every conduit step: inflow capped before the solve, the two no-root cases closed, the root found to 1e-10 | chain at 37.5 cfs −10.181% → 0.000%; flat channel −11.013% → 0.000% (findings F1 and F3); fronts reach the end of a long pipe later (below) |
| `KW_STORAGE` | reports conduit storage with the solver's own weights, 0.6 outlet and 0.4 inlet | with STRICT_KW, a 20,000 ft pipe stopped while filling: −0.002% (stock −25.5%) |
| `ENVELOPE` | a closed conduit may carry its peak normal flow (1.076 × full for a circle) in the split and in the pipe; from v1.3.1 its inlet area lies on the rising limb | `split.inp`: 3 ft pipe's share at the peak 73.78% → 71.68% (dynamic wave 71.34%); chain at 33.5 cfs, outfall peak 35.69 cfs in v1.3, 33.56 in v1.3.1 |
| `INLET` | an outlet takes no more than its entrance passes under inlet control | short steep pipe's share 58.7% → 28.4% (dynamic wave with SWMM5's culvert inlet control: 24.1%) |
| `AREA_GATE` | AREA falls back to HEAD on a step when an outlet starts or stops | overflow pipe set 1.5 ft up starts at minute 11, not 4 (HEAD 11, dynamic wave 14) |
| `DUMMY` | a DUMMY link may leave a split junction | test network runs (stock KW: ERROR 133, DW: ERROR 134); one corpus model needs it (`EXAM2_WITH_DUMMY_LINK_SW5.inp`, then −3.90%) |
| `FLAT` | short adverse conduits pass through; longer ones into an outfall (or all, with reversal off) get a 0.001 grade | the what-if pass, below |
| `LOOP_SCOPE` | loop sweeps replay what the loop cannot reach | same bytes; 5% to 9% faster on OWA user5 |
| `WEIGHTED_CUTS` | breaks a loop at the link set highest, then longest to fill, not by name | renaming one node no longer moves the cut (flows were 0.183 cfs apart; now identical) |
| `AITKEN` | Aitken relaxation of the loop guesses | steps at the 60-sweep cap 75 → 24 on `loop.inp` |
| `HGL_CHECK` | counts loop conduits carrying flow against the water-level difference | `loopactive.inp`: relief pipe R1, 2,238 steps |

**The `;;KW_OPTIONS` line.** `;;KW_OPTIONS SPLIT=HEAD LOOP=ON FEATURES=STRICT_KW,KW_STORAGE` inside `[OPTIONS]` turns the extension on for that file; stock EPA SWMM reads it as a comment and runs (or refuses) the file as before. Whatever the caller sets wins, and a word the engine does not understand is named in the report and ignored. This settles decision 1 ([docs/DECISIONS.md](docs/DECISIONS.md)): a real `[OPTIONS]` keyword would make stock 5.2.4 stop with ERROR 205.

**The price of STRICT_KW.** A conduit routed as one cell that may not make water has to fill before it passes any: on a 20,000 ft pipe the outflow reaches half the inflow at 230 minutes, against 145 under stock kinematic wave and 160 under dynamic wave. Stock arrives on time with water it made.

**FLAT in the corpus.** <!-- FLATCORPUS --> Of the 230 models v1.2's reversal sent to ERROR 141, FLAT runs 205 to the end; of the 1,054 that stop on an adverse conduit (ERROR 115), FLAT runs 996 with reversal off and 984 with it on. With reversal off, 662 keep routing continuity within 1%, 141 between 1% and 5%, 192 beyond. Rerun with STRICT_KW and KW_STORAGE as well, 180 of the 332 beyond 1% come within it (117 stay beyond 5%). Details: [docs/VERIFICATION.md](docs/VERIFICATION.md).<!-- /FLATCORPUS -->

**The v1.2.1 fix (11 December 2026).** Bob sent a patch from another session for a defect in v1.2's AREA rule: once every open outlet left had no flow area from the last step, the water-filling loop stopped (`if ( wSum <= 0.0 ) break;`) and left the rest of the inflow at the junction. An overflow pipe closed by a control rule and then opened (`tests/v13/area_reopened.inp`) shows it: v1.2 strands 14.8 cfs and floods 3.718 ac-ft; with the fix, AREA floods 0.402 ac-ft, as HEAD and CAPACITY do. It also fires on a shipped network: OWA user2 under STEADY with AREA, loops and reversal, where v1.2 left up to 796 cfs at a junction and flooded 34.25 ac-ft; with the fix, 16.19. It is in v1.3, and on its own as v1.2.1 on branch `v1.2.1` (wasm `6cebfe84…`, every v1.2 gate plus the new one passing). Code and details: [docs/DESIGN.md](docs/DESIGN.md#the-v121-fix-folded-into-v13-11-december-2026).

**What the list had wrong,** with the code as it was, is in [docs/DESIGN.md](docs/DESIGN.md#what-the-suggestion-list-had-wrong): ERROR 141 under kinematic wave is an outfall with an outlet link, not one with several inlets; a zero slope is not refused; the loop quality gap does not exist (quality routing does not use the sorted order; measured continuity 0.139% with flow at 0.131%); finding F3 is not the storage weights (KW_STORAGE leaves it at −11.013%) but a first wet step with no root; and of the 68 corpus models a fork still stops once FLAT clears their adverse conduits, 67 have a pump at the fork (14 of them made by reversal) and one a DUMMY link, which DUMMY then runs.

## Building

```sh
tools/build.sh build/kw                       # kwswmm, stockseq, musl twins, both wasm (see the script for the toolchain)
KWSPLIT=1 KWLOOP=1 build/kw/kwswmm model.inp model.rpt model.out
python3 tools/gates.py build/kw               # every gate on models/ and tests/, writes results/gates.json (18: five for v1.3, one for the v1.2.1 fix)
python3 tools/v13_null.py build/v12 build/kw  # v1.3 with no v1.3 option against a v1.2 build, 830 run pairs, 2 differ by the AREA fix (build v1.2 from git first)
python3 tools/v13_features.py build/kw        # what each v1.3 option does, writes results/v13_features.json
node tools/v13_wasm_check.js build/kw         # the v1.3 options in wasm against native musl, 287 runs
python3 tools/owa_user_check.py build/kw      # OWA user1 to user5 against stock 5.2.4, writes results/owa_user.json
python3 tools/corpus_gate.py build/kw /path/to/1729-SWMM5-Models-2030 results/gate_kwsf.jsonl \
        --list results/corpus_set.txt --routing KINWAVE,STEADY,STEADYFLOW --modes 00,11,21,31
python3 tools/corpus_gate.py build/kw /path/to/1729-SWMM5-Models-2030 results/gate_whatif.jsonl \
        --list results/corpus_set.txt --exclude results/interface_models.txt --routing DYNWAVE \
        --force-routing KINWAVE --modes 11,21,31,111 --timeout 120      # the what-if pass (111: HEAD with reversal)
python3 tools/version_check.py build/kw /path/to/1729-SWMM5-Models-2030 results/gate_whatif.jsonl results/version_check.json
python3 tools/summarize.py && python3 tools/update_readme.py
python3 app/build.py && node app/doc/build_docx.js          # dist/swmm5-kw.html and the .docx
node tools/app_check.js                                     # the app, in Chromium (Playwright)
node tests/app/review2.test.js                              # the five app findings as 12 pass/fail checks
python3 tools/fanout_check.py build/kw/kwswmm               # the fan-out gate on its own (also in gates.py)
```

EPA's own CMake build works unchanged on this tree (`cmake -S . -B build && cmake --build build`) and gives `runswmm` and `libswmm5`; they behave as stock until a program calls one of the `swmm_setKw...` functions or a file carries a `;;KW_OPTIONS` line. `KWSPLIT`: 1 HEAD, 2 CAPACITY, 3 AREA, 0 stock. `KWLOOP`: 1 iterate, 0 stock. `KWREVERSE`: 1 reverse adverse conduits, 0 stock. `KWFEATURES`: a number or names separated by commas (`INLET,ENVELOPE,...`), 0 none. `KWFLAT`: `length,slope` for FLAT. A variable left unset is not passed to the engine, so a file's `;;KW_OPTIONS` line may set it; with neither, it is off.

## Using it in another app

Browser, Replit or Node: `wasm/swmm524kw.wasm` + `wasm/wasi-shim.iife.js` + `wasm/kwengine.js`, no compiler needed. Another SWMM5 tree: `patch -p1 < patch/swmm524-kw.patch`, then run the gates. Details, and the rules that bit: [docs/INTEGRATION.md](docs/INTEGRATION.md).

## Repository layout

| Path | |
|---|---|
| `src/` | EPA's source tree with the extension applied (EPA's `README.md` is kept as `README-EPA.md`; `Build.md`, `CMakeLists.txt`, `bindings/`, `tests/` are EPA's, untouched) |
| `models/` | 13 test networks: splits, loops, chains, storage, and dynamic-wave twins |
| `tools/` | build, gates, corpus gate, version check, the regulator and OWA checks, outlier tracing and tree tests, the many-outlet and fan-out checks, the outlet census, figure runs, the browser check, the two command-line drivers |
| `tests/` | the two 65-outlet review networks (`tests/fanout/`), the v1.2 regulator and backwards-conduit networks (`tests/regulators/`), the v1.3 option networks (`tests/v13/`: inlet control, an overflow pipe set high, a DUMMY outlet, two adverse shapes, a renamed loop, a loop with TSS, a loop below 200 conduits, two `;;KW_OPTIONS` files), OWA's user1 to user5 (`tests/owa_user/`, from the corpus at 9ee63bd), finding F4's storage model (`tests/findings/`), and the app's browser checks (`tests/app/`) |
| `patch/` | the extension (v1.3) as a patch against pristine v5.2.4, and the v1 to v1.1, v1.1 to v1.2 and v1.2 to v1.3 changes on their own |
| `wasm/` | the two WebAssembly engines and their JavaScript driver |
| `results/` | every gate record, the figure data, and summaries ([results/README.md](results/README.md)) |
| `docs/` | design, integration, verification, findings, open decisions |
| `lessons/` | what went wrong or nearly did, one page each |
| `app/`, `dist/` | the app's sources and the built app and essay |

## Open decisions

Still open: a version stamp such as `5.2.4-kw`; HEAD or AREA as the default rule; whether apps start with the extension on; how high a regulator junction's level may rise; FLAT's 10 ft and 0.001 defaults. Decided on 4 December 2026: CAPACITY and AREA keep the common level at a junction with a weir, orifice or outlet; reversal of adverse conduits stays all or nothing, as in dynamic wave; a file asks for the extension with a `;;KW_OPTIONS` comment line, not a keyword; every v1.3 option is opt-in; and adverse conduits get an opt-in screening mode (FLAT). [docs/DECISIONS.md](docs/DECISIONS.md).

## AI use

This repository was produced with Claude, Anthropic's AI model, at the request of Robert (Bob) Dickinson, who asked for kinematic wave and steady flow that run loops and node bifurcations, asked for the AREA rule first, chose to keep the work in its own repository, and supplies the model corpus. Claude designed and wrote the C changes on 29 September 2026; on 29 October 2026 (Claude Opus 5.5) it rebuilt everything from EPA's tag in a fresh workspace, wrote the gate tools and ran the corpus gate, wrote the app, the figures, the essay and these documents, and found and corrected the errors in its own September write-up listed above. On 31 October 2026 an outside review of the app found the 64-outlet defect and five ways the app could misreport a run; Claude reproduced each, fixed the engine (v1.1, on Bob's decision, together with the HEAD defect it had found itself that day) and the app, and added the gates that would have caught them. On 4 December 2026 (Claude Opus 5.5), after OWA's user2 and user5 were refused under KINWAVE, Claude extended the split to weirs, orifices and outlets and added the opt-in reversal of adverse conduits that Bob chose (v1.2), wrote the regulator and OWA user1 to user5 checks, reran the what-if pass on every corpus model stock refuses, and traced user2's continuity loss to stock 5.2.4 (finding 4). Later that day, at Bob's request to make an outside list of upgrades, Claude wrote engine v1.3: the eleven options and the `;;KW_OPTIONS` line Bob chose, the tests in `tests/v13/` and the v1.3 tools, the what-if passes with FLAT, and found what causes findings F1 and F3 while making STRICT_KW; it also checked the list against the source and records where it was wrong. On 15 December 2026 (Claude Opus 5.5), after the Lean model of swmm5-transport showed that SWMM5's area inverse returns the falling limb above full flow, Bob asked for ENVELOPE to be fixed first; Claude measured the fault on every closed shape, wrote `kwmod_risingAofS()` and the two v1.3.1 checks, compared v1.3 and v1.3.1 on every test network, reran the gates and rebuilt the wasm and the app (v1.3.1). The checks are mechanical: byte comparison against stock 5.2.4 built from the official tag, on the test networks and the corpus, and of the wasm against native builds. No person has yet reviewed the C changes line by line or rerun the gates on another machine.

## License and credit

EPA SWMM is a work of the U.S. Environmental Protection Agency, in the public domain. Version 5.2.4's engine is Lewis Rossman's design; the extension changes only the kinematic-wave and steady-flow layout checks and adds the allocation and loop iteration beside them. @bjorn3/browser_wasi_shim 0.4.2 (bundled in `wasm/wasi-shim.iife.js`) is licensed MIT OR Apache-2.0.
