# Design and code map

Base: EPA SWMM 5.2.4, tag `v5.2.4`, commit 7952ca8 (this repository's first commit, `4cbd1eb`).
The extension is the diff from `4cbd1eb` to `5c6c060`, also kept as
[`patch/swmm524-kw.patch`](../patch/swmm524-kw.patch), which is now v1.3 against pristine 5.2.4: eleven files,
1,727 lines added, 12 removed. v1 was seven files, 622 lines added and 4 removed; v1.2 nine files, 880 added
and 7 removed. [`patch/kw-v1-to-v1.1.patch`](../patch/kw-v1-to-v1.1.patch),
[`patch/kw-v1.1-to-v1.2.patch`](../patch/kw-v1.1-to-v1.2.patch) and
[`patch/kw-v1.2-to-v1.3.patch`](../patch/kw-v1.2-to-v1.3.patch) are the three later changes on their own.

## Why stock SWMM needs a tree

Kinematic wave and steady flow route a step in one pass, upstream to downstream. Each link takes
its inflow from its upstream node, routes it, and hands its outflow to its downstream node. For
that pass to exist, every node must know its whole inflow before any of its outlets are routed,
and a node must have only one place to send its water. So `flowrout.c` checks the layout first:

* a junction with two or more outlets stops the run with **ERROR 133**;
* a directed cycle (the water can come back to where it started) stops the sort in `toposort.c`
  with **ERROR 131**.

Dynamic wave solves heads at every node together, so it has neither restriction and this
extension never touches it.

## Files touched

| File | What changed | Where to look |
|---|---|---|
| `kwmod.c` (new) | globals `KwSplitMode`, `KwLoopMode`, `KwReverseMode`, `KwBackEdge[]`, `KwBackEdgeCount`, `KwSplitNodeCount`, `KwRegNodeCount`, `KwReversedCount`, `KwStamp`; CSR outlet lists; allocators; adverse-conduit reversal; run statistics | `allocate()`, `allocateLevel()`, `kwmod_getOutflow()`, `kwmod_reverseAdverse()` |
| `flowrout.c` | `validateTreeLayout` marks split junctions instead of raising ERROR 133, and lets a weir, orifice or outlet leave a marked junction instead of raising ERROR 139; `getLinkInflow` hands such a regulator its allocated share; `flowrout_execute` bumps `KwStamp` and branches to `kwLoopExecute` when loops exist; report block in `flowrout_init`; loop summary line in `flowrout_close`; `kwListIDs` | end of file |
| `routing.c` (v1.2) | `routing_open` calls `kwmod_reverseAdverse()` before the links are sorted, KW/SF only | one line |
| `link.c` (v1.2) | `link_reverseConduit(j)`, a public wrapper around the static `conduit_reverse` that dynamic wave already uses | after `conduit_reverse` |
| `toposort.c` | `toposort_sortLinks` calls `kwmod_init`; `topoSort` breaks cycles and flags loop-closing links when `KwLoopMode` is on | `topoSort()` |
| `node.c` | `node_getOutflow`, default branch: `if ( kwmod_isSplitNode(j) ) return kwmod_getOutflow(j, k);` | one line |
| `swmm5.c`, `include/swmm5.h` | `swmm_setKwOptions`, `swmm_setKwReverse` (v1.2), `swmm_getKwStats`; v1.3: `swmm_setKwFeatures`, `swmm_setKwFlat`, `swmm_getKwStatsEx` | end of `swmm5.c` |
| `input.c` (v1.3) | `kwmod_beginInput()` before the counting pass; a comment line in `[OPTIONS]` goes to `kwmod_pragma()` | `input_countObjects()` |
| `kinwave.c` (v1.3) | FLAT pass-through; STRICT_KW and ENVELOPE inflow limits, the two no-root cases, the root tolerance | `kinwave_execute()`, `solveContinuity()` |
| `funcs.h` | declarations for everything in `kwmod.c` | before "Flow/Quality Routing Methods" |

`kwmod_init` runs from `toposort_sortLinks` on the KW/SF path only, so dynamic wave never
allocates or touches any of it. `kwmod_close` runs from `flowrout_close`. EPA's CMake globs
`src/solver/*.c`, so `kwmod.c` is built with no CMake change.

## API

```c
int swmm_setKwOptions(int splitMode, int loopMode);  // before swmm_start
    // splitMode: 0 stock (ERROR 133, 139), 1 HEAD, 2 CAPACITY, 3 AREA
    // loopMode:  0 stock (ERROR 131), 1 iterate
int swmm_setKwReverse(int reverseMode);              // v1.2, before swmm_start
    // reverseMode: 0 stock (ERROR 115), 1 reverse adverse conduits as dynamic wave does
int swmm_setKwFeatures(int features);                // v1.3, before swmm_open; a sum of the option bits below
int swmm_setKwFlat(double length, double slope);     // v1.3, FLAT's limits (model units; defaults 10 and 0.001)
int swmm_getKwStatsEx(double* v, int n);             // v1.3, after swmm_end; v[0..9] as below, then v[10..19]
int swmm_getKwStats(double v[10]);                    // after swmm_end
    // v[0] split junctions      v[1] loop-closing links   v[2] allocations
    // v[3] max allocation imbalance (cfs)                 v[4] steps iterated
    // v[5] mean sweeps          v[6] max sweeps           v[7] steps at the 60-sweep cap
    // v[8] max final loop residual (cfs)                  v[9] mean HEAD bisection iterations
```

Both are exported with EPA's `DLLEXPORT` macro, like the rest of `swmm5.h`. EPA's optional
`BUILD_DEF=ON` build (the legacy 32-bit `bindings/swmm5.def`) does not list them; nobody has
built that variant with the extension.

## Which junctions split

`kwmod_canSplit(node)`: split mode on, node is not STORAGE, DIVIDER or OUTFALL, and every
outlet (links with `node1 == node`, counted as SWMM's directed adjacency counts them) is a
CONDUIT whose cross-section is not DUMMY, or (from v1.2) a WEIR, ORIFICE or OUTLET. A pump
among the outlets still raises ERROR 133 exactly as stock. A junction is considered when it has
two or more outlets, or one outlet that is a weir, orifice or outlet (stock's ERROR 139 case).
Relaxing 133 does not relax 131, 115 (adverse slope; see reversal below), 135 or 141.

## Allocation (`allocate(node)`)

- Target `qT = Node.inflow + Node.overflow`: the quantity stock hands a single outlet.
- `cap_k = Qfull·barrels`, reduced to `qLimit` when set, 0 when the conduit's setting is 0
  (conduit settings are binary under KW/SF in SWMM5).
- `qT ≥ Σcap`: every outlet gets exactly its cap; the excess stays at the node and becomes
  ponding or flooding through the stock node update, as it does for one full pipe.
- **HEAD** (mode 1): bisection on y ∈ [0, max(offset_k + yFull_k)] for
  `Σ min(cap_k, barrels·β·S(A(y − offset_k))) = qT`, stopping at |f| ≤ 1e-10·Σcap or
  80 iterations (22 to 31 is typical). The cap keeps the sum monotone: for a circular pipe
  S(A)/S_full passes 1 at y/D = 0.820 and peaks at 1.076 at y/D = 0.938. The last residual is
  spread only over outlets **below** their cap.
- **CAPACITY** (mode 2): in proportion to `cap_k`, water-filled (an outlet that reaches its cap
  is removed and the rest redistributed).
- **AREA** (mode 3): in proportion to `barrels·Conduit.a1` from the previous step, water-filled;
  falls back to CAPACITY when every weight is zero (the cold start).
- All outlets of a node are computed together at the first request in a sweep and cached under
  `KwStamp`. The stamp moves every sweep, so a loop's re-sweep sees new inflows, and the result
  never depends on which outlet asks first.
- A permanent check keeps the largest `|Σ alloc − min(qT, Σcap)|` (statistic v[3]).

HEAD is an allocation rule at normal depth, not a water surface: it carries no backwater and
no surcharge.

## Junctions with weirs, orifices and outlets (`allocateLevel(node)`, v1.2)

A junction with a regulator among its outlets is allocated by one common water level in every
split mode, because a weir or an orifice has neither a full-flow capacity nor a kinematic-wave
flow area for CAPACITY or AREA to use.

- Each outlet's flow at level y (ft above the junction invert): a conduit at normal flow, capped
  at its capacity, exactly as in HEAD; a weir, orifice or outlet from SWMM5's own equation for it.
  `outletQ` sets the node's `newDepth` to y, calls `link_getInflow` (which reaches
  `weir_getInflow`, `orifice_getInflow` or `outlet_getInflow`), and restores the depth. Under
  KW/SF those functions take the downstream head as the upstream invert, so the discharge is
  free, which is how the stock engine already treats a regulator leaving a storage unit. All
  weir types, end contractions, surcharge, flap gates, closed or partly open settings from
  control rules, and outlet rating curves come with them.
- The level cannot rise above the node's full depth plus its surcharge depth. At that level each
  outlet takes what it can and the rest stays at the node, as for a conduit junction whose
  outlets are all full. SWMM already raises a junction's full depth to the crown of every link
  leaving it, so a conduit can always reach its cap.
- Bisection on y in [0, ceiling] until the bracket is 1e-10 of the ceiling; the outlets' flows at
  the upper end (together at least the inflow) are scaled down on the outlets below a cap, so the
  allocation equals the inflow exactly. A conduit at its cap keeps exactly its cap.
- `getLinkInflow` hands a regulator leaving such a junction its allocated share
  (`kwmod_getOutflow`); stock gives it zero and refuses the layout with ERROR 139.
- A conduit-only junction still goes through `allocate()` unchanged, so every network v1.1 routed
  gives the same bytes in v1.2.

## Adverse conduits (`kwmod_reverseAdverse()`, v1.2, opt-in)

Stock 5.2.4 refuses a conduit whose outlet end is higher than its inlet under KW/SF
(ERROR 115). Dynamic wave never refuses it: `conduit_validate` reverses it first. With
`swmm_setKwReverse(1)` (driver: `KWREVERSE=1`) the extension does the same for KW/SF, before the
links are sorted: `link_reverseConduit` swaps the end nodes, offsets and loss coefficients, makes
the slope positive and sets `Link.direction = -1`. SWMM's output multiplies a link's flow by its
direction, so a reversed conduit's flow is reported negative in the direction it was drawn, as
dynamic wave reports it. The reversal can add outlets to a node (a split) or close a loop; it does
not change what the conduit can do, which under kinematic wave is carry water only from its new
upstream end. Off by default; ERROR 115 stands as in stock.

## Loops

**Sort (`topoSort`).** Stock Kahn's algorithm until the stack empties with links left. Then
force the unfinished node with outlets that has the fewest unsorted inflow links; ties go to the
node with the most inflow links already sorted (the cycle's entry), then to the smallest ID by
`strcmp`, so file order never decides. After sorting, a link is loop-closing when its downstream
node was popped no later than its upstream node and is not an outfall. With `KwLoopMode` 0 the
sort is stock and a cycle still raises ERROR 131.

**Step (`kwLoopExecute`).**
1. Snapshot node `inflow, outflow, overflow, newVolume, newDepth, updated`, the whole
   `Conduit[]` array (`Nlinks[CONDUIT]` entries) and every `Link.newFlow`.
2. Guess each loop-closing link's outflow as `max(Link.newFlow, 0)` from the previous step and
   add the guess to its downstream node's inflow.
3. Stock sweep in sorted order (`updateStorageState`, `getLinkInflow`, kinwave or steady flow),
   except that a loop-closing link's routed outflow is recorded instead of added to its node.
4. Converged when every |routed − guess| ≤ FLOW_TOL (1e-5 cfs) + 1e-6·(largest loop-link flow).
   Otherwise restore the snapshot, take routed as the new guess (blended 0.5 from sweep 20) and
   sweep again, at most 60 times (`KW_MAXSWEEP`).
5. Book `routed − guess` to each receiving node, then stock `setNewNodeState` and
   `setNewLinkState`. Continuity is exact whether or not the iteration converged.

The snapshot is what makes kinematic wave sound here: a KW conduit carries the step's starting
`q1, q2, a1, a2`, and every trial sweep must start from them. Steady flow has no memory.

## Report additions

Only when the run has split junctions, loop links or reversed conduits, so every other run's
report is byte-identical to stock (v1.2 shown; the two v1.2 lines appear only when they apply):

```
  *******************************************
  KW/SF extension v1.2 (modified engine, kwmod.c)
  *******************************************
  Multi-outlet junctions ... 63  (allocation HEAD)
    0.10_UP  102  10SB1 ...
  Junctions with weir, orifice or outlet links ... 1  (common level, SWMM5 regulator equations, every split mode)
    1127
  Loop-closing links ....... 1  (iterated each step)
    704chan
  Adverse conduits reversed ... 1  (as dynamic wave reverses them; flows reported in the drawn direction)
    704chan

  Loop iteration: 4320 steps, mean 2.28 sweeps, max 60, 73 steps at the 60-sweep cap, max residual 0.3628 CFS
```

The report header still says Build 5.2.4 (see [DECISIONS.md](DECISIONS.md)).

## Defects fixed in v1.1 (31 October 2026)

v1 (commit `5c6c060`) had two allocation defects. v1.1 fixes both; `patch/kw-v1-to-v1.1.patch` is
the whole change. On the 13 shipped networks v1 and v1.1 write byte-identical `.out` files in every
mode (78 runs). `tools/version_check.py` runs v1 and v1.1 side by side, in all three rules, on every
corpus network that swmm5-kw routes once switched to KINWAVE (`results/version_check.json`).

### 1. CAPACITY and AREA lost track of capped outlets past the 64th

Found by an outside review of the app on 31 October 2026. The water-filling loop shared by
CAPACITY and AREA kept its "this outlet is capped" flags in a fixed array:

```c
char done[64];
...
if ( idx < 64 && done[idx] ) continue;
...
if ( AllocQ[L] > cap ) { AllocQ[L] = cap; if ( idx < 64 ) done[idx] = 1; capped = 1; }
...
if ( idx < 64 && done[idx] ) remaining -= AllocQ[OutList[m]];
```

An outlet at position 65 or later that hit its cap was clipped but never marked done, so its
share was never taken out of `remaining` and the other outlets were never topped up: part of the
junction's inflow stayed at the junction, and under kinematic wave that is flooding. One junction
with 65 one-foot outlets and the 65th limited to 0.1 cfs (`tools/many_outlets.py 65 65`) left
0.040 cfs behind under AREA and flooded for 2.67 hours; with the limited outlet first, nothing.
The allocation depended on file order, breaking promise 3. HEAD does not use this loop.

v1.1 keeps one flag per outlet in a buffer sized to the network's links at `kwmod_init`
(`Done`, indexed by the junction's slot in the outlet list), so there is no limit on outlets.
The new gate in `tools/gates.py` ("Outlet count and position") runs 63, 64, 65, 66 and 130
outlets with the limited outlet first, 64th, 65th and last, under all three rules: it fails 16
cases on v1 and passes all 90 runs on v1.1 (largest gap 1.1e-13 cfs, no flooding, the same
outflow volume wherever the limited outlet sits). A second gate from the parallel review branch,
`tools/fanout_check.py`, keeps every outlet's name fixed and moves the capped one through the list:
12 failures on v1, none on v1.1, every outlet peak unchanged by position. No corpus network reached
the defect: in the 3,759-model gate set one node has more than 64 outlets (`XPSWMM/CTIA_EXI.inp`,
65 conduits from a node to itself, which stops before routing; `tools/outlet_census.py`,
`results/outlet_census.json`), and across all 4,540 `.inp` files in the corpus repository the one
such model that routes (`XPSWMM/AREA91.inp`, 166 outlets) gives byte-identical output under v1
and v1.1 in every rule.

### 2. HEAD could hand out slightly more than arrived

Found on 31 October 2026 by the corpus what-if pass (`docs/VERIFICATION.md`), on
`XPSWMM/EXTUT17.inp` switched to KINWAVE. Junction `inflow` has two outlets: conduit `37`, a 1 ft
pipe with a full-flow capacity of 0.1126658 cfs, and `supernever`, a trapezoidal overflow channel
whose invert is 100 ft up, with 14,812 cfs of capacity. At one step 0.1126642 cfs arrived, just
under pipe 37's capacity. The bisection stopped when

```c
if ( fabs(f) <= 1.0e-10 * capSum ) break;
```

and with `capSum` = 14,812 cfs that tolerance is 1.48e-6 cfs, coarser than the gap between the
inflow and pipe 37's capacity. The bisection stopped just past that capacity, pipe 37 was capped
at 0.1126658 cfs, and the correction that followed only rescaled outlets below their caps:

```c
if ( AllocQ[L] >= cap ) sumCapped += AllocQ[L];
else sumFree += AllocQ[L];
...
if ( sumFree > 0.0 && qT > sumCapped )
```

Here `sumCapped` > `qT`, so no branch ran and the junction handed out 1.48e-6 cfs more than it
had. In v1 it happened in 20 of the 234 corpus networks swmm5-kw routed in the what-if pass, all
of them XPSWMM tutorial decks (19 `EXTUT*` and `EXIST`), from 2.25e-11 to 1.48e-6 cfs. None of the
shipped test networks reaches it (largest gap 7.1e-15 cfs).

v1.1 adds one branch after that test: when the capped outlets alone exceed what arrived, every
outlet is scaled down to it, which can never break a cap. The evidence it was right before it was
applied is `results/v1/head_fix_check.json` (closes the gap to at most 2.2e-16 cfs in those 20,
changes output in those 20 only); `results/version_check.json` repeats the comparison for v1.1.
Bob decided on 31 October 2026 to ship it with fix 1, since both change the wasm.

## Bugs caught while building (keep them fixed in any port)

The HEAD residual used to be spread over every outlet:

```c
if ( sum > 0.0 )
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        AllocQ[OutList[m]] *= qT / sum;
```

That nudged a capped outlet to 0.9999999·Qfull, which flips KW's inlet area from full to the
lower root of S(A), about 18% of full area. Now only outlets below their cap take the correction.

The loop snapshot was first written as

```c
memcpy(sCond, Conduit, Nobjects[CONDUIT] * sizeof(TConduit))
```

`Nobjects` is indexed by object type, not link subtype, so it would have copied the rain gage
count. It must be `Nlinks[CONDUIT]`. Caught before it ran.

The cycle tie-break first used node index, so the forced node depended on file order and the
loop models' continuity moved with it (0.122% against 0.125%). It now uses inflow counts, then
`strcmp` on IDs.

The first JavaScript driver skipped `swmm_end` after a failed `swmm_start`:

```js
try { if (started) { ex.swmm_end(); ...
```

That left a truncated `.out` on ERROR 133 and 131 runs (390 bytes against 414).
`wasm/kwengine.js` now mirrors `swmm_run`: end and report whenever open succeeded.

## v1.2: weirs, orifices and outlets leaving a junction, and adverse conduits (4 December 2026)

Asked for by Bob after OWA's `user2.inp` and `user5.inp` were refused under KINWAVE. Every
refusal came from the KW/SF layout check in `flowrout.c`. In v1.1 it read:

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

and `kwmod_canSplit` turned down any junction with a regulator outlet:

```c
        if ( Link[L].type != CONDUIT ) return 0;
```

while `getLinkInflow` gave a regulator leaving a junction nothing:

```c
    if ( Link[j].type == CONDUIT ||
         Link[j].type == PUMP ||
         Node[n1].type == STORAGE ) q = link_getInflow(j);
    else q = 0.0;
```

* **ERROR 133** at `TW07010` (user2) and `1127` (user5): `kwmod_canSplit` said no because an
  outlet was a weir.
* **ERROR 139** for `WEIR11@TW07010-TW01250` (user2) and `WEIR1`, `WEIR2`, `WEIR3` (user5):
  stock's rule that a weir, orifice or outlet must leave a storage unit.
* **ERROR 115** for `TW01210` and `TW01230` (user2) and `704chan` (user5): adverse slope.

v1.2 lets a junction split among conduits, weirs, orifices and outlets (above), lets a regulator
leave an allocated junction, and, only when asked, reverses adverse conduits the way dynamic wave
does. With split and loops on and reversal off, both models stop only on ERROR 115; with reversal
on, both run to the end. The gates are in [VERIFICATION.md](VERIFICATION.md).

## v1.3: eleven options, each opt-in, and the `;;KW_OPTIONS` line (4 December 2026)

Asked for by Bob ("try to make these other suggestions") after an outside list of five upgrades
(swmm5-kw v1.1 as its starting point). His choices, 4 December 2026: every new behaviour is opt-in,
so that v1.2's settings give v1.2's bytes; the screening treatment of adverse conduits is added as
an option; and the runtime-switch-or-keyword question (decision 1) is settled by a comment line in
`[OPTIONS]` that stock EPA SWMM reads as a comment.

`KwFeatures` holds the options as bits (`funcs.h`, `KWF_*`). `swmm_setKwFeatures(bits)` or
`KWFEATURES=` (a number, or names separated by commas) sets them; 0, the default, is v1.2.

| Bit | Name | What it does | Code |
|---|---|---|---|
| 1 | `INLET` | caps each conduit outlet in HEAD and the common level at what its entrance passes under inlet control: the depth above its inlet invert must reach critical depth plus (1 + entrance loss) velocity heads, `yc + (1+Ke)·q²/(2g·A(yc)²)`; solved for q by bisection, so the sum stays monotone in the level | `inletEnergy()`, `inletQ()`, `branchQ()` |
| 2 | `ENVELOPE` | uses the monotone envelope of the section factor: above the depth where S(A) peaks a conduit keeps β·Smax (1.0757 × full flow for a circular pipe), in the split and, through the inflow limit and the inlet area (on the rising limb from v1.3.1, `kwmod_risingAofS()`), in `kinwave.c` | `branchCap()`, `branchQ()`, `kinwave_execute()`, `kwmod_risingAofS()` |
| 4 | `AREA_GATE` | under AREA, finds the common level each step; if it says an outlet whose flow area last step was zero should now run, or the other way round, that step is allocated by HEAD | `allocate()` |
| 8 | `DUMMY` | lets a DUMMY conduit leave a split junction: the level cannot rise above the lowest DUMMY invert; the other outlets take their flows at that level and the DUMMY outlets there share the rest | `kwmod_canSplit()`, `allocateLevel()` |
| 16 | `FLAT` | screening treatment of adverse conduits, before reversal: one no longer than 10 ft (`swmm_setKwFlat`) passes its inflow straight through in the drawn direction, as a DUMMY link does; a longer one that ends at an outfall, or every longer one when reversal is off, gets a 0.001 grade in the drawn direction (β, full flow and maximum flow rescaled by the square root of the slope ratio). What is left is reversed if reversal is on, else ERROR 115 | `kwmod_flatAdverse()`, `kinwave.c`, `flowrout.c` |
| 32 | `LOOP_SCOPE` | in each looped step, links whose upstream node the loop guesses cannot reach (breadth-first from the downstream node of every loop-closing link) are routed once; later sweeps replay their first-sweep result instead of routing them again | `kwmod_loopPrep()`, `kwLoopExecute()` |
| 64 | `WEIGHTED_CUTS` | where the sort must break a cycle, chooses the node whose cut links sit highest (largest smallest inlet offset), then take longest to fill (full-flow travel time L·Afull/Qfull), then the stock rules | `topoSort()` |
| 128 | `AITKEN` | relaxes the loop guesses with Aitken's Δ² factor (Irons and Tuck, vector form, kept within 0.05 to 1.5) from the second sweep, instead of plain substitution then halving from the twentieth | `kwLoopExecute()` |
| 256 | `STRICT_KW` | closes kinematic wave's own mass balance in every conduit step (below) | `kinwave_execute()`, `solveContinuity()` |
| 512 | `KW_STORAGE` | reports a conduit's volume as `0.6·a2 + 0.4·a1` of its area, the storage the scheme conserves (WT = 0.6), not `0.5·(a1 + a2)` | `setNewLinkState()` |
| 1024 | `HGL_CHECK` | after each looped step, counts the conduits on a cycle that carry at least 1% of their full flow while the water level at their downstream node stands above the level at their upstream node: dynamic wave would run them the other way | `kwmod_hglCheck()`, `kwmod_hglList()` |

### The `;;KW_OPTIONS` line

```
[OPTIONS]
FLOW_ROUTING         KINWAVE
;;KW_OPTIONS SPLIT=HEAD LOOP=ON REVERSE=OFF FEATURES=STRICT_KW,KW_STORAGE FLAT_LENGTH=10 FLAT_SLOPE=0.001
```

`input_countObjects` passes every comment line inside `[OPTIONS]` to `kwmod_pragma()`; stock EPA
skips it as a comment, so the same file runs in stock 5.2.4 (and gives stock's refusals there).
`SPLIT` takes NONE, STOCK, OFF, HEAD, CAPACITY, AREA or 0 to 3; `LOOP` and `REVERSE` take ON, OFF,
YES, NO, 1, 0; `FEATURES` takes the names above or a number; the two `FLAT_` values are in model
units. A value the caller set (`swmm_setKwOptions` and the other setters, or the driver's
environment variables) wins over the line: `kwmod_beginInput()` starts each open from the caller's
settings, and the line fills only what the caller left unset. A word not understood is reported
and ignored. The driver and `wasm/kwengine.js` pass a setting only when it is given, so a file's
line takes effect when the caller says nothing.

### STRICT_KW: the four places kinematic wave leaks

`kinwave_execute` solves the finite-difference continuity equation for one conduit, normalised by
full area and full flow,

```
dxdt·[WT·(aout − a2) + (1 − WT)·(ain − a1)] + WX·(qout − qin) + (1 − WX)·(q2 − q1) + q3 = 0
```

with WT = WX = 0.6, a1, q1 the inlet area and flow and a2, q2 the outlet's from the last step, and
the inlet area set from the inflow by normal flow, `ain = A(qin)`. Summed over steps, the storage
terms telescope to `WT·aout + (1 − WT)·ain` and the flow terms to the flows booked, so the scheme
conserves water exactly, if four things hold. In stock 5.2.4 none does. The code as it was:

1. **The equation is solved with the inflow offered, then the conduit is credited with full
   flow** (finding F1). At and above capacity, `qin > 1`, and only after the solve:

   ```c
        qout = Beta1 * xsect_getSofA(pXsect, aout*Afull);
        if ( qin > 1.0 ) qin = 1.0;
   ```

   The upstream node gives up full flow, the outflow was computed for more. STRICT_KW caps `qin`
   before the solve (at β·Smax with ENVELOPE).
2. **No root: the inlet holds more water than has arrived.** On a conduit's first wet step the
   inlet area jumps to `A(qin)`, and `(1 − WT)·ain·dxdt` is more water than one step's inflow can
   supply; `f(0) = C2 > 0` and `solveContinuity` gives up:

   ```c
    // --- if lower/upper bound functions both positive then use no flow
    else if ( fLo > 0 )
    {
        *aout = 0.0;
        n = -3;
    }
   ```

   The outflow is zero, `ain` stays, and the difference is water made. This is finding F3: in the
   flat 1,000 ft channel at 0.03 cfs it is 285.4 ft³ in the one step, the whole of the −11.01%.
   STRICT_KW keeps zero outflow and lowers the inlet area to what the balance allows,
   `ain − C2·WX / ((1 − WT)·dxdt)`, never below zero; the inlet fills as the water arrives. The
   other no-root case (`-2`, the outflow would have to exceed what the bounding area carries)
   takes the outflow that balances at that area, `−(C1·aout + C2)`.
3. **The root is found to 0.001 of full area.**

   ```c
static const double EPSIL   = 0.001;   // convergence criterion
   ```

   The balance residual is `dxdt·WT/WX` times the area error, and `dxdt = L/Δt · Afull/Qfull` is
   large in a long or flat conduit (about 450 for a 20,000 ft, 3.5 ft pipe at a slope of 0.0002
   and a 30 s step). STRICT_KW uses 1e-10.
4. **Storage is reported as the plain average of the two end areas**, `flowrout.c`:

   ```c
        a = 0.5 * (Conduit[k].a1 + Conduit[k].a2);
   ```

   while the scheme conserves `0.6·a2 + 0.4·a1`. This matters only when a run ends with a conduit
   part full and its ends unequal, as in a long pipe still filling. KW_STORAGE reports the
   conserved volume.

With STRICT_KW and KW_STORAGE on, routing continuity is 0.000% on every kinematic-wave test network
but two (`storage.inp` 0.003%, `loop_tree.inp` −0.001%), across the whole chain sweep from 20 to
46 cfs, in all nine flat-channel cases, and on a 20,000 ft pipe stopped while filling (−0.002% at
six hours, where stock 5.2.4 reports −25.5%). The cost, measured on that pipe: the front reaches
the outlet later, at 230 minutes against stock kinematic wave's 145 and dynamic wave's 160; on a
1,000 ft pipe 15 minutes against 10 and 10. A one-cell conduit that must fill before it passes
water arrives late; stock arrives on time with water it made. Numbers:
`results/v13_features.json`.

### The other options, measured

All from `tools/v13_features.py` on `tests/v13/` and `models/` (native musl build):

* **INLET** on `tests/v13/inlet_steep.inp` (a mild 3 ft pipe and a 100 ft, 5% slope, 1.5 ft pipe
  with an entrance loss of 0.5): the steep pipe's share at the peak is 58.7% under HEAD, 28.4% with
  INLET; dynamic wave gives 52.8%, and 24.1% when that pipe is given culvert code 1, which turns on
  SWMM5's own inlet control. On `split.inp`, whose pipes are mild, INLET changes the peaks by at most
  0.011 cfs.
* **ENVELOPE** on `split.inp`: the 3.0 ft pipe's share at the peak is 73.78% under HEAD, 71.68% with
  ENVELOPE, 71.34% under dynamic wave, closing 86% of the gap. On the chain above capacity it also
  ends finding F1 (+0.19% at 37.5 cfs), because the pipe accepts up to its peak normal flow
  (1.076 × 33.35 cfs); the outfall peaks at 36.05 cfs (stock: 36.08, with water made; v1.3, before the
  inlet-area fix below, 36.02).
* **AREA_GATE** on `tests/v13/area_gate.inp` (a 3 ft overflow pipe set 1.5 ft above a 1.5 ft pipe):
  AREA's cold start is CAPACITY, so the overflow pipe starts at minute 4; with the gate it starts at
  minute 11, as under HEAD (dynamic wave: minute 14); three steps fell back to HEAD.
* **DUMMY** on `tests/v13/dummy_split.inp`: stock KINWAVE stops with ERROR 133 and stock DYNWAVE with
  ERROR 134; with the option it runs (routing continuity 0.064%). In the corpus it matters once:
  with FLAT clearing its adverse conduits, `Hydraulics/EXAM2_WITH_DUMMY_LINK_SW5.inp` forced to
  KINWAVE stops at a fork with a DUMMY outlet (ERROR 133), and DUMMY runs it (continuity −3.90%).
* **FLAT**, below, and in the corpus ([VERIFICATION.md](VERIFICATION.md)).
* **LOOP_SCOPE** writes the same bytes on every loop network tried; it saved 5% to 9% of the run
  time on OWA user5 (medians of seven runs, three sessions on a busy two-core machine: 1,545 to 1,464 ms,
  1,522 to 1,390 ms and 1,519 to 1,396 ms) and 2% to 7% on `loop_tree.inp`, nothing measurable on the
  small loops. The snapshot, the restore and the
  per-step work outside the sweep still touch every node and link, and mean sweeps were 1.1 to 2.3.
* **WEIGHTED_CUTS**: on the shipped loops the stock rule already cuts the relief pipe, so the bytes
  do not change. Rename `loopactive.inp`'s J1 to K1 (`tests/v13/loopactive_renamed.inp`) and the
  stock rule, which falls back to the smallest ID, cuts the main pipe instead; the converged flows
  differ from the original by up to 0.183 cfs. With WEIGHTED_CUTS the cut returns to the relief
  pipe and every flow matches the original exactly.
* **AITKEN**: steps that reached the 60-sweep cap fell from 75 to 24 on `loop.inp`, 5 to 0 on
  `loopactive.inp`, 73 to 25 on `loop_tree.inp` and 2 to 1 on user5; mean sweeps on `loop.inp` from
  2.31 to 1.80; largest change in any link's peak 0.058 cfs.
* **HGL_CHECK** on `loopactive.inp`: relief pipe R1 carries flow against the head in 2,238 steps
  (largest 7.17 ft, in a step where J1 overflowed and SWMM set its depth to full) and C2 in 627;
  on user5 with reversal, `704pipe` in 325 steps (1.51 ft). The levels are SWMM's kinematic-wave
  node depths: the highest water surface, offsets included, among the conduits at the node. A
  conduit set high with a trickle of flow lifts its upstream node to its offset, which is why
  conduits below 1% of full flow are not counted.

### FLAT on the two shapes it is for

| Network | Stock KW | v1.2, reversal off | v1.2, reversal on | FLAT | Regraded by hand, stock KW |
|---|---|---|---|---|---|
| `adverse_outfall.inp` (last pipe 0.4 ft uphill into the outfall) | ERROR 115 | ERROR 115 | ERROR 141 | runs, outfall peak 15.028 cfs | runs, 15.028 cfs |
| `adverse_short.inp` (8 ft connector rising 0.2 ft) | ERROR 115 | ERROR 115 | runs, outfall peak **0** (every drop stranded at J2) | runs, passes 15.023 cfs | runs, 15.023 cfs |

### Report additions (v1.3)

From v1.3 the block always names v1.3, and appears whenever the run splits, loops, reverses, has an
option on or read a `;;KW_OPTIONS` line. Lines from several runs, shown together; each appears
only when it applies:

```
  KW/SF extension v1.3 (modified engine, kwmod.c)
  *******************************************
  Settings from the ;;KW_OPTIONS line ...  SPLIT LOOP FEATURES  (the rest from the caller or off)
    Not understood and ignored: BOGUS
  Options on .........  FLAT HGL_CHECK STRICT_KW
  ...
  Junctions with a DUMMY outlet ... 1  (level stops at the lowest DUMMY invert; the DUMMY takes the rest)
  Adverse conduits passed through ... 1  (no longer than 10 ft)
  Adverse conduits regraded ... 1  (to 0.001, in the direction drawn)

  Adverse head around loops ... 2737 steps, 2 conduits (carrying 1% of full flow or more; KW node depths)
    R1                         2238 steps, largest 7.171 ft
  Strict kinematic wave ... 95 conduit steps changed; in the largest, stock 5.2.4 would have made or lost 36.26 ft3
  Volume through passed-through adverse conduits: 1.754e+05 ft3
  AREA steps allocated by HEAD (an outlet started or stopped): 3
```

`swmm_getKwStatsEx` v[10] to v[19]: adverse conduits passed through, regraded, volume through the
passed-through ones (ft³), steps with adverse head around a loop, the largest such head (ft),
conduit steps STRICT_KW changed, the most water one of them would have made or lost in stock (ft³),
junctions with a DUMMY outlet, AREA steps allocated by HEAD, outlet allocations limited by inlet
control.

### The v1.2.1 fix, folded into v1.3 (11 December 2026)

Found in another session and sent by Bob as `kw-v1.2-to-v1.2.1-kwmod.patch` (kept as
[`patch/kw-v1.2-to-v1.2.1.patch`](../patch/kw-v1.2-to-v1.2.1.patch)). Under AREA, the water-filling
loop in `allocate()` stopped as soon as every outlet still open had zero weight, and in v1.2 it read:

```c
        for ( iter = 0; iter < nOut + 1 && remaining > 0.0; iter++ )
        {
            ...
            if ( wSum <= 0.0 ) break;
```

An outlet's AREA weight is its flow area from the last step. One that took nothing last step has
none, and AREA never gives it any again unless every outlet is dry (the cold start, which falls
back to CAPACITY). So when the outlets with area are all at capacity, the rest of the inflow was
left at the junction although an open outlet could take it. `tests/v13/area_reopened.inp` shows
it: a control rule closes a 3 ft overflow pipe for the first 40 minutes and then opens it; under
AREA in v1.2 the allocation leaves 14.8 cfs behind and the junction floods 3.718 ac-ft, against
0.402 ac-ft (the 40 closed minutes) under HEAD and CAPACITY. The fix weighs what is left by
capacity once no open outlet has area, and allows twice the passes for the switch:

```c
        for ( iter = 0; iter < 2 * nOut + 2 && remaining > 0.0; iter++ )
        ...
            if ( wSum <= 0.0 )
            {
                if ( useArea ) { useArea = 0; continue; }
                break;
            }
```

With it AREA floods 0.402 ac-ft, the same as HEAD and CAPACITY, and the largest allocation gap is
3.6e-15 cfs (new gate in `tools/gates.py`). It fires on one shipped network too: OWA `user2.inp`
under STEADY with AREA, loops and reversal, where v1.2 left up to 796 cfs unallocated at a junction
and flooded 34.253 ac-ft; with the fix, 2.3e-13 cfs and 16.187 ac-ft. No other of the 830 run pairs
in `tools/v13_null.py` changes. AREA_GATE already avoided the case, by allocating such a step by
HEAD. The fix is in v1.3 (report line `KW/SF extension v1.3`, wasm `24252951…`), and on its
own as v1.2.1, branch `v1.2.1`: v1.2 plus the patch, wasm `6cebfe84…`, every v1.2 gate and the new
one passing, its report still stamped v1.2 until Bob numbers it.

### The v1.3.1 fix: ENVELOPE's inlet area (15 December 2026)

ENVELOPE's inlet area in `kinwave.c` called SWMM5's inverse of the section factor and expected the
rising limb:

```c
        if ( qin >= Beta1 * pXsect->sMax ) ain = xsect_getAmax(pXsect) / Afull;
        else ain = xsect_getAofS(pXsect, qin/Beta1) / Afull;
```

Between full flow and the peak, `xsect_getAofS` returns the falling-limb area by design:
`circ_getAofS` returns the full area for `psi >= 1`, `invLookup` searches a section-factor table only
above its maximum when the value is ambiguous, and `generic_getAofS` brackets between `aMax` and
`aFull`. Thirteen closed shapes have a peak above full flow, and on every one ENVELOPE's inlet area in
that band came out 2% to 11% larger than the rising-limb area (`tools/envelope_shapes.c`). The extra
area is stored water no inflow brought: on the chain with 33.5 cfs held, v1.3's outfall peaked at
35.69 cfs. Found through the Lean model of swmm5-transport (SWMMBobSWMM6/swmm5-transport-lean,
`AofS.short_above_full` and `phantom_area`), which proves the coded inverse returns an area carrying
full flow, short of the inflow, and past the rising limb.

v1.3.1 adds `kwmod_risingAofS()`, a bisection on `[0, aMax]`, where `S(A)` rises, to 1e-10 of the
full area or 60 halvings, and uses it for `sFull < qin/Beta1 < sMax`:

```c
        if ( qin >= Beta1 * pXsect->sMax ) ain = xsect_getAmax(pXsect) / Afull;
        else if ( qin/Beta1 > pXsect->sFull ) ain = kwmod_risingAofS(pXsect, qin/Beta1) / Afull;
        else ain = xsect_getAofS(pXsect, qin/Beta1) / Afull;
```

`branchQ()` and `branchCap()` go from depth to area (`xsect_getAofY`), which has one answer, and are
unchanged; so is the split on `split.inp` (71.68%). Measurements: README, "What changed in v1.3.1".

### What the suggestion list had wrong

Checked against the 5.2.4 source and measured; the code as it was:

* **ERROR 141.** The list called it "OUTFALL node has multiple incoming links" and proposed lifting
  a single-inlet check. The kinematic-wave check tests only whether an outfall has an outlet link:

  ```c
          case OUTFALL:
            if ( Node[j].degree > 0 )
            {
                report_writeErrorMsg(ERR_OUTFALL, Node[j].ID);
            }
            break;
  ```

  In the what-if pass, 230 models stopped there with v1.2's reversal on, typically because the last
  conduit ran uphill into its outfall and reversal turned it into the outfall's outlet
  (`XPSWMM/DATA14.inp`, conduit 203). FLAT grades such a conduit instead of reversing it.
* **"Zero or adverse slope fails conduit_validate."** Only adverse does; a zero fall gets EPA's
  minimum drop and WARNING 04. And for one conduit the crown slope equals the invert slope, so
  "max(S_crown, S_min)" is S_min: FLAT uses a fixed minimum grade.
* **The loop quality gap.** The list said `qualrout_execute` makes one pass over the sorted links,
  so a loop-closing link would feed stale concentrations. It does not use the sorted order at all:

  ```c
    for ( i = 0; i < Nobjects[LINK]; i++ ) findLinkMassFlow(i, tStep);
  ```

  and `findLinkMassFlow` carries `Link[i].oldQual`, last step's concentration, for every link alike.
  `tests/v13/loop_quality.inp` (loopactive with 100 mg/L TSS): quality routing continuity 0.139%,
  flow routing 0.131%.
* **Finding 3's cause.** The list put it on the storage weights and expected KW_STORAGE to remove
  it. KW_STORAGE leaves all nine flat-channel errors exactly where they were (−11.013% stays
  −11.013%); the cause is the no-root case above, which STRICT_KW closes (0.000% in all nine).
* **The 691 blocked models.** v1.2 had already taken weirs, orifices and outlets. With FLAT
  clearing the adverse conduits, 68 corpus models still stop at a fork (ERROR 133): 67 have a pump
  among the fork's outlets (53 as drawn; in 14 more, reversal turns a pump station's inlet pipe
  into a second outlet), and one a DUMMY link, which the DUMMY option then runs.
