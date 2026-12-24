# Verification

The extension makes five promises. Each has a gate that checks it by machine, and every gate
writes its record into `results/`. The numbers live in those records and in the README's
results block, which `tools/update_readme.py` writes from them; this page says what each gate
proves, what it does not, and how to rerun it.

"Stock" always means unmodified EPA 5.2.4 built from the repository's first commit (`4cbd1eb`, EPA's tag unchanged), driven
by `tools/stockmain.c` with the same call sequence as the extended driver `tools/kwmain.c`
(open, start, step, end, report, close). `swmm_run` writes the report's time-series section
differently from an explicit step loop, so comparing `runswmm` with a stepped driver would
report differences that are not the extension's.

## The promises and their gates

| # | Promise | Gate | Tool |
|---|---|---|---|
| 1 | **Off means stock.** With both options off (the default) the bytes are stock 5.2.4, ERROR 133 and 131 included | Stock refusals reproduced with modes 0/0; corpus mode 00 identical on every KINWAVE/STEADY model | `tools/gates.py`, `tools/corpus_gate.py --modes 00,...` |
| 2 | **On changes nothing it has no business changing.** A network with nothing to split or loop gives stock's bytes in every mode | Null gate on the tree networks; corpus modes 11, 21, 31 on every model stock runs | `tools/null_gate.sh`, `tools/corpus_gate.py` |
| 3 | **No order dependence.** Shuffling `[JUNCTIONS]` and `[CONDUITS]` changes nothing, and neither does where an outlet sits in the file | Three seeded shuffles of each split and loop network; one junction with 63 to 130 outlets and a limited outlet first, 64th, 65th and last, three rules (v1 failed this past the 64th outlet: `docs/DESIGN.md`, "Defects fixed in v1.1") | `tools/order_check.py`, `tools/many_outlets.py` via `tools/gates.py` |
| 4 | **Conservation.** An allocation hands out exactly what arrived, up to the outlets' combined capacity; a loop's leftover is booked. Holds to rounding on every shipped network and every corpus network in v1.1; v1 broke it by up to 1.48e-6 cfs on 20 corpus networks (HEAD) and left water behind past the 64th outlet (CAPACITY, AREA) | Largest gap between flow allocated and flow available, over every step and rule (`swmm_getKwStats` v[3]); v1 against v1.1 on every corpus network that routes | `tools/gates.py`, `tools/version_check.py` |
| 5 | **One engine, one answer.** The wasm engine is the same engine | `.out` bytes of `swmm524kw.wasm` against native musl, every network, every mode; the same for the stock wasm | `tools/wasm_check.js` |

Plus two reproducibility checks: `tools/build.sh` rebuilds both `.wasm` files byte for byte, and
`tools/check_patch.sh` confirms that `patch/swmm524-kw.patch` applied to pristine v5.2.4
reproduces `src/` exactly.

"Identical" means the `.out` file byte for byte and the `.rpt` byte for byte after removing the
three wall-clock lines (`Analysis begun on`, `Analysis ended on`, `Total elapsed time`).

## The corpus gate

`tools/corpus_gate.py` runs each model of a list through stock and through swmm5-kw once per
mode, with the caps swmm5-rust's gate used (3 GiB address space, 2 GiB per file, 300 s per run,
two at a time). The list is `results/corpus_set.txt`: the 3,759 models of
[SWMMBobSWMM6/1729-SWMM5-Models-2030](https://github.com/SWMMBobSWMM6/1729-SWMM5-Models-2030)
(commit 9ee63bd) that swmm5-cplus and swmm5-rust were gated on. Three passes:

1. Models whose `FLOW_ROUTING` is KINWAVE or STEADY (or absent, which means KINWAVE), modes
   00, 11, 21 and 31: the only models the extension can act on.
2. Models routed DYNWAVE (or with a routing keyword 5.2.4 rejects), mode 11: the extension is
   on but has nothing to do.
3. The 163 models that read or write interface files (`results/interface_models.txt`, from
   swmm5-rust), modes 00 and 11, one at a time: run in parallel, two models in one folder can
   share a file.

`tools/summarize.py` classifies each model: **identical** in every mode; **refused by stock,
run by swmm5-kw** (stock stopped with ERROR 131 or 133, mode 00 reproduced that exactly, and the
modes with the extension on ran without an error); **stock crashes, same crash** (a code-review
deck on which stock dies with a signal and swmm5-kw dies at the same point with the same partial
output; C's behaviour there is undefined, so this shows only that the extension did not change
it); **inconclusive** (stock did not finish: the time cap or the 2 GiB file cap); **different**
(anything else; there have been none).

What the corpus shows: the extension leaves alone every model it has no business changing.
What it does not show: much about the extension itself. Real models that need a split or a loop
under kinematic wave have long since been converted to dividers or to dynamic wave, so the
corpus contains one model stock refuses for a loop and none it refuses for a fork. The evidence
about the split rules is the five small networks in `models/`.

## The what-if pass

Because the corpus barely exercises the extension, a fourth pass asks a harder question:
`tools/corpus_gate.py --force-routing KINWAVE --modes 11,21,31` copies each DYNWAVE model (interface-
file models left out) beside the original with its routing switched to KINWAVE, and runs the
copy through stock and through swmm5-kw. No one built those models for kinematic wave, so this
measures how often real networks contain a fork or a loop, and whether swmm5-kw routes them. It
does not measure whether the answers are right: those networks depend on the backwater that
kinematic wave leaves out. The record is `results/gate_whatif.jsonl`; the counts are in the
README's results block (`summary.json`, `whatif`). A 120 s cap per run applies.

It also extends the null-effect test to every switched model stock can route: there swmm5-kw must
give stock's bytes.

Large continuity errors among the networks swmm5-kw ran were traced one at a time with
`tools/conduit_balance.sh`, a diagnostic build that keeps a volume balance for every conduit and
lists the conduits whose volume balance fails worst (in every case seen, they delivered more than
they received), how many steps each spent at full capacity, and whether it
leaves a split junction. The 30 largest are classified in `results/whatif_outliers.json`:
compared with stock DYNWAVE on the original file, and assigned to finding F1 (extra water from conduits
at capacity), F3 (extra water from flat conduits that never fill, models with EPA's WARNING 04), the
model itself (stock DYNWAVE fails too), or not attributed. The F3 attribution was shown directly
on `XPSWMM/ATTEN.inp`, and F1 on `XPSWMM/UPWSH1.inp` and `NCIMM_ROUTING/river.inp`, by deleting
forks (`tools/tree_variant.py`) so stock 5.2.4 routes the network: stock's continuity error is then
as large as swmm5-kw's or larger (`results/tree_tests.md`, made by `tools/tree_tests.py`). For the
others it rests on the matching signature.

The same pass found the HEAD overshoot defect (`docs/DESIGN.md`, "Defects fixed in v1.1").

## What the gates missed, and the v1.1 reruns

v1's gates ran CAPACITY and AREA only on the five small split and loop networks, none with more
than three outlets at a junction, and the what-if pass ran HEAD only. So the defect that an outside
review found on 31 October 2026, capped outlets past the 64th lost by CAPACITY and AREA, had no
test that could reach it. v1.1 adds the outlet-count gate, and every corpus pass was rerun on the
v1.1 engine, the what-if pass now in all three rules (`--modes 11,21,31`). The v1 records are kept
in `results/v1/`. `tools/version_check.py` builds v1 from git history and runs v1 and v1.1 side by
side on every network the what-if pass routes, in all three rules (`results/version_check.json`).

The reruns gave every model the same verdict v1 did: no model different in any of the four passes,
the same one network refused by stock and run by swmm5-kw, the same 10 stock crashes and the same 11
models that could not be compared (README, results block). In the version check, HEAD output
changed in exactly the 20 networks where v1's HEAD defect fired, and CAPACITY and AREA output
changed in none.

Two records needed a second look. One what-if run, `OWA_EXTRAN/longTS_extran1.inp` under
CAPACITY, first came back different: it had hit the 120 s cap while writing a 2.1 GB report, so its
files were cut short. Run again alone with `--timeout 900`, it was identical to stock in `.out` and
`.rpt`; the record carries a `rerun` note. And in the interface-file pass, two models that read a
hotstart file (`IO-37_use-hotstart.inp` and `Individual_Infiltration_Per_Subcatchment_use_HS.inp`)
ran this time, where under v1 stock stopped with ERROR 331 (cannot open hot start interface file),
because a model run earlier in the reruns had saved that file. swmm5-kw matched stock byte for byte
both times. That is why the count of models stock stops on in that pass went from 45 to 43; the
engine had nothing to do with it. The gate runs in the corpus checkout, so files that models save
stay there between passes.

## v1.2: regulators, reversal, and OWA user1 to user5

Three new checks, all run by `tools/gates.py` or beside it:

- **v1.1 against v1.2 on the shipped networks.** The 15 networks in `models/` and `tests/fanout/`
  in six settings (off, HEAD, CAPACITY, AREA with loops, HEAD with reversal, reversal alone): 90
  runs, `.out` byte-identical between the two engines. A network with no regulator junction and
  no adverse conduit never reaches the new code.
- **The regulator gate** (`tools/regulator_check.py`, networks in `tests/regulators/`): six
  networks with weirs, an orifice and an outlet leaving a junction, alone and beside a channel,
  and one conduit drawn uphill. 72 checks: stock 5.2.4 and swmm5-kw with the options off give the
  same ERROR 133/139/115; with them on the network runs; the largest allocation gap is at most
  7.1e-15 cfs; CAPACITY and AREA give HEAD's bytes at a regulator junction; three shuffles with
  the regulator sections moved ahead of `[CONDUITS]` change no peak; and under STEADY routing, where
  every link's reported flow is its allocation, the split was recomputed independently in Python
  from the equations (rectangular channel at normal flow, transverse weir, functional outlet) for
  255 reporting periods: largest difference 2.1e-6 cfs, which is the `.out` file's single
  precision. The conduit drawn uphill, reversed, gives every value in the `.out` of the same chain
  drawn downhill in stock 5.2.4, with that conduit's flow negated; stock dynamic wave reports it
  negative too. The orifice network is checked for refusals, conservation, rule and order only,
  not against an independent orifice equation.
- **OWA user1 to user5** (`tools/owa_user_check.py`, networks in `tests/owa_user/`): 19 checks,
  listed in `results/owa_user.json`. The README's results block has the comparison with stock
  dynamic wave.

The WebAssembly gate now runs the regulator networks too, in five settings including reversal:
115 of 115 `.out` files byte-identical to the native musl build.

**The what-if pass, rerun.** The 1,799 switched models stock 5.2.4 refuses were rerun on v1.2 in
modes 11, 21, 31 and 111 (HEAD with adverse conduits reversed); the 1,412 it runs cannot reach the
v1.2 code (they have no regulator leaving a junction and no adverse conduit, or stock would stop
them). Of 1,460 models stock refuses with ERROR 133, 131, 139 or 115, v1.2 runs 371 to the end in
all three rules with adverse conduits refused (v1.1: 234) and 1,150 with them reversed. The 234
networks v1.1 routed give the same routing continuity and the same `swmm_getKwStats` in all three
rules under v1.2. One run with reversal hit the 120 s cap (`SWMM5_NCIMM/669_Subs_4500_Nodes.inp`,
which stock dynamic wave does not finish in 300 s either). No native KINWAVE or STEADY model in
the corpus has a regulator leaving a junction or an adverse conduit, so the KINWAVE/STEADY,
DYNWAVE and interface-file passes, which v1.2 cannot change, were not rerun.

## v1.3: eleven options and the `;;KW_OPTIONS` line

Every v1.3 behaviour is opt-in, so the first promise is that v1.3 with none of it set is v1.2.

- **v1.3 against v1.2** (`tools/v13_null.py build/v12 build/kw`, v1.2 built from git at
  `074276c`): the 29 networks in `models/`, `tests/fanout/`, `tests/regulators/`,
  `tests/findings/` and `tests/owa_user/`, each under KINWAVE and STEADY (dynamic-wave decks also as
  written), in seven settings of split, loop and reversal, each run once with no v1.3 setting and
  once with `KWFEATURES=0` given: 830 run pairs. Before the v1.2.1 fix was folded in, 0 differed in
  the `.out` bytes or the `.rpt` (clock lines and the one line naming the extension's version
  aside). With it, 2 differ, both the same run: OWA `user2.inp` under STEADY with AREA, loops and
  reversal, where v1.2 left up to 796 cfs unallocated at a junction (`swmm_getKwStats` max
  imbalance 796) and flooded 34.253 ac-ft, and the fixed engine leaves 2.3e-13 cfs and floods
  16.187 ac-ft. From v1.3 the version line reads v1.3 whenever the block appears.
- **Five gates in `tools/gates.py`** (18 in all with the v1.2.1 gate below, every one passing): `KWFEATURES=0` given
  changes nothing (46 run pairs); the `;;KW_OPTIONS` file runs alone with the same `.out` as
  `KWSPLIT=1 KWLOOP=1`, `KWSPLIT=0` from the caller wins (ERROR 133), and stock EPA reads the line
  as a comment (same `.out` and errors as the file without it); LOOP_SCOPE gives full sweeps' bytes
  on four loop networks; STRICT_KW with KW_STORAGE keeps routing continuity within 0.003% on all 20
  kinematic-wave test networks; and seven option runs in WebAssembly match native musl byte for
  byte, every option used at least once.
- **The v1.2.1 fix** (gate in `tools/gates.py`, `tests/v13/area_reopened.inp`): an overflow pipe
  closed by a control rule for 40 minutes and then opened; HEAD, CAPACITY and AREA all flood
  0.402 ac-ft (the closed minutes) with an allocation gap of 3.6e-15 cfs, where v1.2's AREA left
  14.8 cfs behind and flooded 3.718 ac-ft. Branch `v1.2.1` (v1.2 plus only this fix) passes all
  twelve v1.2 gates and this one; its wasm (`6cebfe84…`) rebuilds byte for byte.
- **WebAssembly** (`tools/v13_wasm_check.js`): each of the eleven options on its own, STRICT_KW
  with KW_STORAGE, AREA with AREA_GATE, all eleven together, and FLAT with non-default limits, on
  the 11 networks in `tests/v13/` and 8 in `models/`, plus the `;;KW_OPTIONS` files with nothing
  passed: 287 of 287 `.out` files byte-identical to the native musl build (272 of 272 before the
  AREA fix and its network were added). `tools/build.sh` run
  twice into two directories gives the same `swmm524kw.wasm` (`24252951…`, with the AREA fix).
- **What each option does** (`tools/v13_features.py`, `results/v13_features.json`, 631 engine runs):
  the measurements in [DESIGN.md](DESIGN.md) ("The other options, measured") and
  [FINDINGS.md](FINDINGS.md) ("What causes F1 and F3").
- **The app** (`tools/v13_app_check.js`, Chromium): an option ticked reaches the engine and the
  page names it; a ticked option marks an earlier result out of date; "Let the file decide" runs
  `split_pragma.inp` with nothing passed (stock: ERROR 133). 9 of 9. The in-page gate runs all 26
  menu networks plus the 65-outlet case: 27 of 27, 132 runs.

**FLAT in the what-if pass.** <!-- V13WHATIF --> Every dynamic-wave corpus model forced to KINWAVE that v1.2 left refused for an adverse conduit, rerun with FLAT (`tools/corpus_gate.py --features 16`, HEAD with loops, 120 s cap). Of the 230 models v1.2's reversal sent to ERROR 141, FLAT runs 205 to the end; of the 1,054 that stop on an adverse conduit (ERROR 115), FLAT runs 996 with reversal off and 984 with it on. With reversal off, 662 keep routing continuity within 1%, 141 between 1% and 5%, 192 beyond. Rerun with STRICT_KW and KW_STORAGE as well, 180 of the 332 beyond 1% come within it (117 stay beyond 5%). What still stops: ERROR 141 in 20 of the first group (outfalls with an outlet link as drawn, which stock refuses too) and ERROR 133 in 4; in the second, ERROR 133 in 51 and 65 (forks with a pump among the outlets; one, `Hydraulics/EXAM2_WITH_DUMMY_LINK_SW5.inp`, a DUMMY link, which the DUMMY option runs) and ERROR 141 in 5 and 3 (stock refuses every one of these with ERROR 141 too); 3 runs hit the 120 s cap. Records: `results/gate_whatif_v13_141.jsonl`, `_115.jsonl`, `_strict.jsonl`; summary `results/v13_whatif.json` (`tools/v13_whatif_summary.py`).<!-- /V13WHATIF -->

**Checked against the source, not run:** that `qualrout.c` routes quality in link index order
with last step's link concentrations (`findLinkMassFlow`, `Link[i].oldQual`), so a loop needs no
special treatment; measured on `tests/v13/loop_quality.inp`, quality continuity 0.139%, flow 0.131%.

## Comparison with dynamic wave

`tools/figure_runs.py` runs the split and loop networks under swmm5-kw and under stock dynamic
wave, sweeps the chain's inflow from 20 to 46 cfs, and writes `results/figdata.json`, which
every chart in the essay and the split table in the README read. It uses the musl builds,
because the wasm engines the app runs match them; on these networks the glibc builds give the
same split flows and continuity to the reported precision.

## History

**29 September 2026** (first build, in the Kleinian SWMM session): the null gate on 36 tree
models (Kleinian presets in DW, KW and SF, SI and US, chains, a flooding tree, storage) × 4
mode settings, 144 runs, identical; stock refusals reproduced; order independence on 8 split
and loop cases; conservation 8.9e-16 cfs; wasm against native musl 124 of 124. Those 36 models
are not in this repository.

**29 October 2026** (this repository): the patch applied cleanly to a fresh checkout of EPA's
tag, and `tools/build.sh` rebuilt `swmm524kw.wasm` with the same SHA-256 as September's, so the
engine is the same binary. Every gate above was rerun, the corpus gate was run for the first
time, and three statements in the September write-up were corrected (README, "Corrections").

**31 October 2026** (v1.1): two allocation defects fixed (`docs/DESIGN.md`, "Defects fixed in
v1.1"), the outlet-count gate added, every gate rerun (all pass), v1 and v1.1 compared byte for byte
on the 13 test networks in six mode settings (78 runs, identical), and every corpus pass rerun on
v1.1, the what-if pass in all three rules. `tools/build.sh` rebuilds the new `swmm524kw.wasm`
(`8d57faa0…`) byte for byte in a second build directory.

**4 December 2026** (v1.2, then v1.3): v1.2's regulators and reversal with their gates and the
what-if rerun; later that day v1.3's options, the v1.2 equivalence check, five new gates, the
WebAssembly and app checks, and the FLAT what-if passes.

**15 December 2026** (v1.3.1): ENVELOPE's inlet area put on the rising limb. v1.3 and v1.3.1 compared
with ENVELOPE off on all 40 networks in `models/` and `tests/`, in four mode settings with no option
and with four sets of the other ten (800 runs, 0 `.out` differences); with ENVELOPE on, 14 of 80 runs
change, every one a network whose inflow enters the band between full and peak flow. Every gate rerun
(`tools/gates.py`). New checks: `tools/envelope_shapes.c` (13 shapes, the fixed area within 2.8e-11 of
the full area of an independent bisection) and `tools/envelope_swmm4.py` (SWMM 4.4H's printed
hydrographs, `results/envelope_swmm4.json`).

## What a person has not checked

The C changes have not been reviewed line by line by anyone but their author (Claude). The gates
have run on one machine (Ubuntu 24.04, GCC 13.3, musl 1.2.4, Clang 18) and in Node 22 and
headless Chromium; not on Windows, not with MSVC, and not with EPA's optional `.def` export
build, which does not list the new functions. The v1.3 options were measured on small test
networks (FLAT also on the corpus); none has been compared with dynamic wave on a real network,
and FLAT's 10 ft and 0.001 defaults are Claude's, not yet confirmed by Bob.
