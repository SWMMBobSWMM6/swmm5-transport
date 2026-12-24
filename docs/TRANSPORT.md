# swmm5-transport: the SWMM4 Transport block solution inside SWMM5

Version 0.1, 14 December 2026; base engine moved from swmm5-kw v1.3 to v1.3.1 on 24 December 2026. Written for engineers and for AI readers who need the details behind the README: what the code does, where it lives, how it was checked, and what it cannot do.

## What it is

`FLOW_ROUTING TRANSPORT` is a fourth routing method for EPA SWMM 5.2.4, built on swmm5-kw v1.3.1. Each conduit is routed the way the SWMM 4.4H Transport block routes it (`ROUTE.FOR`, `TRANS.FOR`, `FIRST.FOR` in SWMMEnablement/WCH_2004_SWMM44H). Everything around the conduits stays SWMM5: input, storage units, dividers, pumps, weirs, orifices, outlets, control rules, quality, LID, RDII, groundwater, the report and the binary output. Forks and directed loops use the KW/SF extension, which is on by default under TRANSPORT.

SWMM5's kinematic wave (`kinwave.c`) solves the same finite-difference continuity equation as Transport, with the same 0.6/0.6 weights. The two differ in three places, and `tranrout.c` puts Transport's version of each back.

## Turning it on

| How | Effect |
|---|---|
| `FLOW_ROUTING TRANSPORT` in `[OPTIONS]` | Always wins. Stock EPA 5.2.4 stops on this line with ERROR 205, as it should: the results are not kinematic wave |
| `;;KW_OPTIONS ROUTING=TRANSPORT` in `[OPTIONS]` of a KINWAVE file | Transport here; stock EPA reads a comment and runs kinematic wave |
| `swmm_setTransport(1)` before `swmm_open`, or `KWTRANSPORT=1` for the driver | Routes a KINWAVE file with Transport. `0` keeps a file with the comment line on kinematic wave |

All three give the same `.out` bytes on the test chain. The report says which switch was used ("Turned on by ..."). A DYNWAVE or STEADY file is not switched by the caller or the comment line, only by the keyword.

```sh
gcc -O2 -w -Isrc/solver -Isrc/solver/include src/solver/*.c tools/kwmain.c -lm -o trswmm
trswmm model.inp model.rpt model.out          # FLOW_ROUTING TRANSPORT in the file
KWTRANSPORT=1 trswmm kw_model.inp m.rpt m.out # a KINWAVE file, routed by Transport
```

The driver prints `transport wet=... meanPasses=... maxQfQs=... surNodes=... surPeakFt3=... noRootAbove=... noRootBelow=... noRootOther=...` (also available from `swmm_getTransportStats(double* v, int n)` after `swmm_end`).

## The three changes to a conduit step

### 1. Total-head slope iteration

Transport recomputes each conduit's full flow every step from the slope of the total head along it. In ROUTE.FOR it reads:

```fortran
     WSLOPE = SLOPE(M) + P2(M)*(DEPTH(A1) - DEPTH(A2)) + DV
     IF(WSLOPE.LE.SLOPE(M)) WSLOPE = SLOPE(M)
                         OMEGA = 0.50
     IF(ITER.GT.NITER+3) OMEGA = 0.33
     QFULL(M) = P1(M)*SQRT(WSLOPE)
     QFULL(M) = (1.0-OMEGA)*QOLD+OMEGA*QFULL(M)
     DELQ     = ABS(QFULL(M)-QOLD)
     IF(DELQ.LT.EPSIL*QFULL(M)) ITER = 0
```

`P2 = GEOM1/DIST`, so `P2*(DEPTH(A1)-DEPTH(A2))` is (y1 − y2)/L, and `DV` is (V1² − V2²)/(2gL). In `tranrout.c`:

```c
ws = S0 + (y1 - y2) / len + dv;
if ( ws <= S0 ) ws = S0;
qOld = Qf;
qNew = Qs * sqrt(ws / S0);
Qf = (1.0 - omega) * qOld + omega * qNew;
if ( fabs(Qf - qOld) < EPSIL * Qf ) pass = NITER;   // converged: route once more, stop
```

What carries over from Transport: up to NITER = 4 routing passes a step. The first pass takes the start-of-step depths and later passes take the pass before. The full flow is under-relaxed by 0.5 and carries over from one step to the next. EPSIL = 0.0001. The 0.33 relaxation never comes into play: TRANS.FOR's counter stops at NITER + 3. The iteration is skipped for a conduit that is surcharged, and for one Transport flags as supercritical, `(1.486/n) sqrt(S0/32.2) D^(1/6) 0.3 >= 1` (FIRST.FOR). The head slope can only raise the full flow, never lower it below the slope value. Q(A)/Qfull keeps the section's own shape, so the head slope scales the curve without changing its shape.

### 2. Capacity, then surcharge storage

A conduit takes inflow up to its maximum normal flow, PSIMAX × full flow: 1.076 for a circular pipe in SWMM5's tables, and 1 for an open section. The inlet area lies on the rising limb of Q(A). Above that, TRANS.FOR surcharges the conduit:

```fortran
C     IF CONDUIT CAPACITY EXCEEDED, STORE EXCESS AT UPSTREAM NON-CONDUIT
C     CONDUIT ASSUMED TO FLOW FULL AT UPSTREAM END.
C     QFULL BASED ON CONDUIT SLOPE.
         QFULL(MI)    = P1(MI)*SQRT(SLOPE(MI))
         IF(BARREL(MI).GE.1.0) SURGE2(M) = (QINN - QFULL(MI)) * DT*BARREL(MI) + SURTMP
```

and `SURGE2(M)/DT` comes back into the manhole's inflow on the next step. In `tranrout.c` the conduit takes exactly its slope-based full flow and runs full at its inlet. The remainder stays at the upstream node. Under TRANSPORT every junction and divider keeps that water, whatever `ALLOW_PONDING` says (`tranrout_canStore`, used in `flowrout.c` and `stats.c`), and SWMM5's own "drain the ponded water" step offers it to the conduit again next step. The storage is unlimited, as in Transport. Nothing floods out of a junction under TRANSPORT. The rpt's Node Flooding Summary lists the stored water as "ponded", and the TRANSPORT Surcharge Storage Summary gives hours and peak stored volume per node.

Note the gap Transport leaves: a pipe can carry up to 1.076 × full flow, but once the inflow passes that, it carries 1.0 × full flow.

### 3. When continuity has no root

ROUTE.FOR's rules, in order: when the continuity line lies above the Q-A curve (`-C1*ALFMAX - C2 > P4`), the outflow is the inflow if that is above full flow, otherwise full flow. When `C2 > 0` (the equation wants negative outflow), the outflow is zero. Otherwise last step's values are kept. These are counted, by kind, in the summary table.

When two roots exist (closed section, one on each limb of Q(A)), Transport takes the first crossing met walking its table from last step's outlet area, in the direction the inlet area moved. `solveCont` does the same with the two brackets [0, A at Qmax] and [A at Qmax, Afull].

Also from ROUTE.FOR: a conduit with no inflow and last outflow at or below QMINRTE = 1e-5 cfs stays dry.

## What a TRANSPORT run does with everything else

The report block lists what this solution can only approximate in the model it is running, counted:

* pumps with depth or head curves (TYPE2, TYPE3, TYPE4): they read the normal-flow depth at their inlet node
* weirs, orifices, outlets: free discharge, no tailwater
* outfalls with a FIXED, TIDAL, TIMESERIES or NORMAL stage: stage ignored, no backwater
* flap gates: nothing flows backwards anyway
* force mains: routed as gravity conduits at their slope
* control rules: they read normal-flow depths, not water levels

Not modelled at all: backwater, reverse flow, pressurized surcharge. The refusals stay as kinematic wave has them: an adverse conduit is ERROR 115 unless reversal (`KWREVERSE=1`) or the FLAT option is asked for, and a pump at a fork is ERROR 133.

## Code map

| File | Change |
|---|---|
| `src/solver/tranrout.c` | new: settings, per-conduit state (iterated full flow at step start and latest pass, PSIMAX, supercritical flag), the conduit step, root search, report header and summary tables, statistics |
| `kinwave.c` | `kinwave_execute` hands a conduit to `tranrout_execute` under TRANSPORT. With no slope or no full flow, `tranrout_execute` returns −1 and kinwave.c routes the conduit itself |
| `flowrout.c` | junctions keep a surcharge (`canPond`); header written in `flowrout_init`, summary and free in `flowrout_close` |
| `stats.c` | ponded-volume statistics follow the same rule |
| `routing.c` | mode resolved before the layout is sorted, KW/SF defaults (split HEAD, loops on, unless set); `tranrout_beginStep` / `tranrout_endStep` around each routing step |
| `project.c` | `FLOW_ROUTING TRANSPORT` sets RouteModel to KW and Transport on |
| `report.c` | "Flow Routing Method ...... TRANSPORT" |
| `kwmod.c` | `kwmod_transportDefaults`; `ROUTING=TRANSPORT|KINWAVE` on the `;;KW_OPTIONS` line; Transport reset per input |
| `swmm5.c`, `include/swmm5.h` | `swmm_setTransport`, `swmm_getTransportStats` |
| `tools/kwmain.c` | `KWTRANSPORT`, prints the transport line |

`patch/kw-v1.3.1-to-transport-v0.1.patch` is the whole change against swmm5-kw v1.3.1 (12 files, 736 lines added, 2 removed). Applied to a clone of swmm5-kw main, it reproduces `src/` exactly. `TRDEBUG=<conduit ID>` prints that conduit's state every step to stderr.

## Verification

### Against SWMM 4.4H Transport (the reference)

`tests/transport/harness.py` writes each network twice from the same numbers: as a SWMM4 Transport deck (manholes type 19, conduits, the type 21 divider, R1 inflow cards) and as a SWMM5 .inp. It runs the deck in SWMM 4.4H built with gfortran (`build_swmm44h.sh` from WCH_2004_SWMM44H). It runs the .inp under TRANSPORT, KINWAVE and DYNWAVE, and compares every printed hydrograph, step by step, at the 60 s routing step.

One adjustment is made, and it changes no hydraulics. SWMM5 takes an external inflow at the start of a routing step, while TRANS.FOR advances TIME first and takes it at the end. Uncorrected, this shows up as a one-step lag (0.28 cfs on a 17 cfs/h rising limb). The harness writes the SWMM5 time series one step earlier, so both engines route the same inflow.

<!-- HARNESS -->

Worst over all printed elements of each case (NSE of the hydrograph, peak difference, volume difference):

| Case | What | SWMM5 TRANSPORT vs SWMM4 | stock KINWAVE vs SWMM4 | DYNWAVE vs SWMM4 |
|---|---|---|---|---|
| `c1_chain_partfull` | 3 x 500 ft 2 ft pipes at 0.5%, peak 10 cfs (Qfull 16.0) | NSE 1.0000, peak 0.02%, vol 0.00% | NSE 1.0000, peak 0.14%, vol 0.40% | NSE 0.9993, peak 0.66%, vol 0.14% |
| `c2_chain_envelope` | same, peak 17 cfs: between full flow (16.0) and maximum flow (17.3) | NSE 1.0000, peak 0.00%, vol 0.00% | NSE 0.9995, peak 1.51%, vol 0.45% | NSE 0.9993, peak 0.55%, vol 0.12% |
| `c3_chain_surcharge` | same, peak 25 cfs: surcharge storage at the first manhole | NSE 1.0000, peak 0.01%, vol 0.00% | NSE 0.9087, peak 4.44%, vol 12.95% | NSE 0.8267, peak 54.38%, vol 0.10% |
| `c4_long_mild` | 3 x 3000 ft 3 ft pipes at 0.2%, sharp peak 20 cfs (Qfull 30.0) | NSE 1.0000, peak 0.01%, vol 0.24% | NSE 0.9991, peak 1.65%, vol 1.20% | NSE 0.9718, peak 7.64%, vol 2.86% |
| `c5_tree_confluence` | two branches (2 ft, 1.5 ft) into a 2.5 ft trunk (Qfull 22.1) that surcharges at the confluence | NSE 1.0000, peak 0.01%, vol 0.02% | NSE 0.9979, peak 3.10%, vol 0.66% | NSE 0.9933, peak 3.49%, vol 0.52% |
| `c6_box_chain` | 3 x 800 ft 3 ft x 4 ft boxes at 0.3%, peak 60 cfs | NSE 1.0000, peak 0.00%, vol 0.07% | NSE 0.9993, peak 10.95%, vol 0.19% | NSE 0.9991, peak 1.21%, vol 0.23% |
| `c7_steep_supercritical` | 3 x 400 ft 1.5 ft pipes at 5%: Transport flags them supercritical, no iteration | NSE 1.0000, peak 0.03%, vol 0.01% | NSE 1.0000, peak 0.03%, vol 0.15% | NSE 0.9983, peak 0.45%, vol 0.16% |
| `c8_flat_long` | 4 x 1500 ft 4 ft pipes at 0.08%, peak 30 cfs (Qfull 39.0) | NSE 1.0000, peak 0.28%, vol 0.06% | NSE 0.9989, peak 3.99%, vol 1.17% | NSE 0.9945, peak 2.66%, vol 0.45% |
| `c9_cutoff_divider` | Transport type 21 divider = SWMM5 CUTOFF divider at 6 cfs; two outfalls | NSE 1.0000, peak 0.01%, vol 0.00% | NSE 0.9995, peak 1.04%, vol 0.56% | NSE 0.9178, peak 29.16%, vol 20.82% |
| `c10_twin_barrels` | 3 x 600 ft twin 2 ft barrels at 0.4%, peak 30 cfs (2 x 14.3 full) | NSE 1.0000, peak 0.00%, vol 0.00% | NSE 0.9994, peak 3.97%, vol 0.39% | NSE 0.9991, peak 0.61%, vol 0.15% |
| `c11_trapezoid_channel` | 3 x 2000 ft trapezoidal channels (6 ft base, 2H:1V, 4 ft deep, n 0.035) at 0.1%, peak 150 cfs | NSE 1.0000, peak 0.02%, vol 0.01% | NSE 0.9967, peak 0.47%, vol 0.71% | NSE 0.9585, peak 10.40%, vol 0.80% |

<!-- /HARNESS -->

The surcharge cases match in the bookkeeping too. On `c3` SWMM4's Conduit Surcharge Summary gives element 101 surcharged for 113 minutes with peak stored volume 1.74E+04 ft³. The TRANSPORT Surcharge Storage Summary gives node 1 1.90 h (114 steps counted inclusively) and 17,392.8 ft³.

The continuity errors agree in size, but the signs are opposite. SWMM4 reports (B − A)/B, outflow plus storage over inflow; SWMM5 reports (inflow − outflow)/inflow. Example, `c4`: SWMM4 +2.733%, swmm5-transport −3.125%. Both say the scheme made about 3% water in 3,000 ft pipes, which is kinematic wave's own behaviour in long conduits (swmm5-kw finding F1).

The remaining differences come from the section tables. SWMM4 interpolates its 51-point Q-A table; SWMM5 uses its own S(A) tables and functions. The two-root rule follows Transport's search, and the inlet area on the rising limb comes from bisection between full and maximum flow.

The cases cover partly full flow, the band between full and maximum flow, surcharge storage at one node and at a confluence, a cutoff divider with surcharge in the undiverted branch, twin barrels, a closed box, an open trapezoid, steep pipes flagged supercritical, and flat long pipes where the head-slope iteration does the most. They do not cover lift stations (type 20), storage units (type 22), the weir and tabular dividers (types 23, 26), the backwater element (type 25), irregular channels, dry-weather flow or quality. Under TRANSPORT those are SWMM5's own objects, not Transport's, so a SWMM4 comparison would test the mapping between the two programs rather than the routing.

### Null effect

`tools/transport_null.py`: with Transport off, swmm5-transport and swmm5-kw v1.3.1 write the same `.out` bytes and the same `.rpt` (clock lines aside). The check ran on the 40 networks in `models/` and `tests/` (KINWAVE, STEADY and DYNWAVE, among them the 65-outlet fan-outs, the regulator networks, the v1.3 option networks and OWA user1 to user5), in four KW/SF settings: off; HEAD + loops; AREA + loops + reversal; HEAD + loops + STRICT_KW, KW_STORAGE and ENVELOPE. 160 runs, 0 differences. swmm5-kw v1.3.1 is itself stock 5.2.4 byte for byte with its options off, so swmm5-transport with nothing switched on is stock EPA SWMM 5.2.4.

### The move to swmm5-kw v1.3.1

**The base engine moved on 24 December 2026.** swmm5-kw v1.3.1 corrects one opt-in option, ENVELOPE: for an inflow between full flow and maximum flow it now takes the inlet area on the rising limb of Q(A), as TRANSPORT already did (finding F-T1). swmm5-transport took that change by itself, and TRANSPORT's own 736 lines are untouched. `patch/kw-v1.3-to-v1.3.1.patch` is the change; `src/` is v1.3.1 plus `patch/kw-v1.3.1-to-transport-v0.1.patch`.

The old and new builds of this engine were run side by side on the 73 networks in `models/` and `tests/` (24 December 2026):

| Setting | Runs | `.out` files that differ |
|---|---|---|
| ENVELOPE off: options off; HEAD + loops; AREA + loops + reversal; HEAD + loops + STRICT_KW and KW_STORAGE | 292 | 0 |
| TRANSPORT asked for by the caller, ENVELOPE off and on | 146 | 0 |
| HEAD + loops + ENVELOPE | 73 | 17 |

The last row is the correction itself. The harness against SWMM 4.4H, rerun on the new build, gives the same values as before in every field of `results/transport_harness.json`, and the null effect against swmm5-kw v1.3.1 is again 160 runs, 0 differences. `wasm/swmm524tr.wasm` matches a native musl build in 292 of 292 runs (`tools/transport_wasm_check.js`). The old wasm was first rebuilt byte for byte from the old source with the same toolchain. The corpus what-if below ran on the v1.3 base without ENVELOPE and was not repeated.

### The corpus what-if

`tools/transport_whatif.py` took every model in SWMMBobSWMM6/1729-SWMM5-Models-2030 (the 3,759-model set in `results/corpus_set.txt`, less the 170 that read interface files) whose file says DYNWAVE: 3,218 models. It ran each one three ways with the same build: as written (DYNWAVE), forced to KINWAVE with the KW/SF extension on (HEAD split, loops iterated), and forced to TRANSPORT. Records: `results/transport_whatif.jsonl`; summary: `results/transport_whatif_summary.json`.

**Which models run.** TRANSPORT and KW/SF finish exactly the same 1,782 models. Of the rest, both stop on the same refusals: 1,054 with an adverse conduit (ERROR 115, reversal off), 21 with a pump at a fork (133), 17 with an outfall that has an outlet link (141), 7 with a divider or a junction with a pump (139). Both also stop on the same input errors as DYNWAVE itself: 284 files that stock 5.2.4 cannot read (mostly SWMM6 or 5.3 keywords). The same 9 runs stop KW/SF and TRANSPORT without a report: 6 crash-test decks from the OpenSWMM code review (empty curves, NaN geometry) and 3 long-term runs at the 1 GiB file cap. DYNWAVE stops on nearly the same set. Two decks with NaN inputs (`IO-01_nan-roughness`, `IO-01_nan-routing-step`) crashed the first build of `tranrout.c`; v0.1 hands such a conduit back to kinwave.c, which stops with ERROR 103 as kinematic wave does. On a seeded sample of 400 finished models, v0.1 writes the same `.out` bytes as the build the corpus ran on (`results/transport_v01_equivalence.json`).

**Where all three finished** with inflow and an outfall (1,009 models):

| | DYNWAVE | KINWAVE + KW/SF | TRANSPORT |
|---|---|---|---|
| Routing continuity within 1% | 618 | 699 | **770** |
| Routing continuity beyond 25% | 157 | 35 | 39 |
| Models with flooding loss | 352 | 394 | **75** |
| Models that stored a surcharge | | | 457 |
| System outfall peak within 5% of DYNWAVE | | **292** | 204 |
| System outfall volume within 5% of DYNWAVE | | 344 | **357** |
| Median outfall peak against DYNWAVE | | −25.0% | **−19.5%** |
| Outfall peak nearer DYNWAVE's (ties 406) | | 331 | 272 |

TRANSPORT closes its water balance more often than either: within 1% in 770 of 1,009 models. It floods in 75 against 394, because a surcharged junction keeps its water. Storage units still overflow by SWMM5's rule. Across the whole corpus, TRANSPORT loses water to flooding in 196 models; in 189 of them a storage unit is among the flooded nodes. The other 7 are copies of one tunnel example (`TunnelMH`), where the report lists no flooded node yet the routing continuity shows a flooding loss. That case is not traced yet. Kept water also means more volume reaches the outfalls, so on volume TRANSPORT is nearer dynamic wave. On peaks it is mixed. The median peak deficit is smaller, but fewer models land within 5%, because a full pipe passes only its full flow while dynamic wave pushes more under pressure. Neither kinematic method is near dynamic wave in most of these models: they were built for dynamic wave, with storage, pumps, weirs and outfall stages that need a water level.

## Findings

**F-T1. SWMM5's `xsect_getAofS` gives the full area above full flow.** For a circular pipe, `circ_getAofS` in `xsect.c` reads:

```c
double circ_getAofS(TXsect* xsect, double s)
{
    double psi = s / xsect->sFull;
    if (psi == 0.0) return 0.0;
    if (psi >= 1.0) return xsect->aFull;
```

Between full flow and maximum flow (psi from 1 to 1.076) a pipe has a rising-limb area of 0.82 to 0.97 of full, but this returns 1.0. Stock kinematic wave never asks for it, because `kinwave.c` sets the inlet area to full whenever the inflow reaches full flow. Transport does ask. The first build of `tranrout.c` used `xsect_getAofS` there, and on `c2` the inlet area jumped to full and back, giving a one-step outflow of 17.56 cfs from a 17.0 cfs inflow. `inletArea` now uses SWMM5's inverse below full flow and bisection on the rising limb between full and maximum flow.

**F-T2. One step of inflow timing.** SWMM5 takes external inflows at the start of a routing step; Transport takes them at the end. swmm5-transport keeps SWMM5's convention, as it does for every other SWMM5 object. A Transport deck converted to SWMM5 lags by one routing step unless its inflow series moves one step earlier.

**F-T3. Sub-second steps.** Transport was written for routing steps of minutes. A dynamic-wave deck forced to TRANSPORT keeps its 0.5 s or 1 s step. On flat pipes the head-slope iteration then lifts full flow far above the slope value: EPA's `pump_exam.inp` reaches Qf/Qs = 11.7, and in that deck continuity wants negative outflow on tens of thousands of conduit steps. Run times grow with the steps × up to four passes; `pump_exam` takes about 44 s against 9 s under kinematic wave. A model meant for TRANSPORT should use a Transport-sized step.

**F-T4. Nothing floods.** Unlimited surcharge storage means a model that floods under DYNWAVE or KINWAVE keeps all its water under TRANSPORT and releases it later through pipes running full. Outfall volumes then sit above dynamic wave's and peaks below it. This is Transport's behaviour, not a defect, but it is the largest difference a user will see.

## Open decisions (Bob's)

1. **Surcharge storage limit.** Unlimited, as Transport has it (now), or a limit (the node's ponded area times a depth, or `ALLOW_PONDING NO` meaning flood as kinematic wave does).
2. **Forks and loops on by default under TRANSPORT.** Now on (HEAD split, loops iterated) because dynamic wave runs them. Transport itself had only explicit dividers.
3. **Inflow timing.** SWMM5's start-of-step convention (now) or Transport's end-of-step for TRANSPORT runs.
4. **Supercritical override.** SWMM4 let a negative DIST force a conduit supercritical. There is no SWMM5 field for it; a `;;KW_OPTIONS` word could carry a list.
5. **Version stamp.** The report block says v0.1; the header still says Build 5.2.4.

## Limits

This is a kinematic method. It routes one way, downstream, with no water level. Use it to reproduce or screen SWMM4 Transport work, or as a fast kinematic option that keeps surcharged water. It is not a design method for systems where backwater, tailwater or pressure flow decide the answer.

## AI use

swmm5-transport was built with Claude, Anthropic's AI model, in December 2026, at the request and under the direction of Robert (Bob) Dickinson, who chose the problem and supplied the SWMM 4.4H source and the swmm5-kw engine it extends. Claude read ROUTE.FOR, TRANS.FOR and FIRST.FOR, wrote `tranrout.c` and its hooks in ten SWMM5 source files and the command-line driver, built SWMM 4.4H with gfortran, wrote the test harness, the eleven paired networks, the null-effect and corpus scripts, ran them, and wrote this document and the README. The checks are mechanical: hydrographs scored step by step against SWMM 4.4H's printed output, byte comparison of `.out` and `.rpt` against swmm5-kw v1.3.1, and the corpus runs. No person has yet reviewed the C changes line by line or run the SWMM4 comparisons independently. Bob is responsible for what is published.
