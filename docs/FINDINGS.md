# Four behaviours of stock EPA SWMM 5.2.4

A note on sign. SWMM reports the routing continuity error as (inflow − outflow) ÷ inflow, where
outflow includes flooding, losses and the change in storage. A **negative** error means the run
reports more water leaving than ever entered: water made, not lost. F1 to F3 make water; F4 loses
it (a positive error).

All four surfaced while building and gating the extension. None is caused by it: each appears
in unmodified 5.2.4 on a network with nothing to split and no loop. F1 and F2 were remeasured
on 29 October 2026 with the builds from `tools/build.sh` (the three September points match); F3
was found on 31 October.

## F1. Kinematic wave makes water when a pipe runs at or just above capacity

`models/chain30.inp`, `chain34.inp`, `chain40.inp`: three 3 ft circular pipes in series, full-flow
capacity 33.35 cfs, an inflow that ramps to 30, 34 or 40 cfs, holds for 2.5 hours and recedes.
Stock 5.2.4, routing continuity error:

| Inflow | glibc build | musl build (and wasm) |
|---|---|---|
| 30 cfs | 0.124% | 0.124% |
| 34 cfs | **−1.596%** | **−1.599%** |
| 40 cfs | −0.064% | −0.064% |

September measured those three. On 29 October `tools/figure_runs.py` swept the held inflow from
20 to 46 cfs in steps of 0.5 (`results/figdata.json`, `chain_sweep`) and found the three points
had missed the worst of it:

| Inflow (cfs) | 33.0 | 33.5 | 34 | 35 | 36 | 37 | **37.5** | 38 | 40 |
|---|---|---|---|---|---|---|---|---|---|
| Continuity, glibc (%) | 0.155 | −0.266 | −1.596 | −4.180 | −6.639 | −9.029 | **−10.180** | −0.479 | −0.064 |
| Continuity, musl (%) | 0.155 | −0.267 | −1.599 | −4.179 | −6.639 | −9.030 | **−10.181** | −0.481 | −0.064 |

Below capacity the error is a tenth of a percent. From 33.5 cfs it grows steadily to −10.2% at
37.5 cfs, four cfs above capacity, then falls back to half a percent at 38 cfs. A model whose
peak happens to sit in that band reports a tenth more water leaving than came in.

The corpus what-if pass (DYNWAVE models switched to KINWAVE) shows how large this gets on real
networks. `XPSWMM/UPWSH1.inp` switched to KINWAVE reports −10,066% under swmm5-kw. Made into a tree
so that stock 5.2.4 will route it (`tools/tree_variant.py`, one outlet removed at its single split
junction), stock reports −10,069%: conduit `DCH_HU`, at full capacity for all 4,320 steps, delivers
39.6 million ft³ more than it receives (`tools/conduit_balance.sh`). `NCIMM_ROUTING/river.inp`:
−62.3% under swmm5-kw, −63.4% from stock on the tree, nearly all of it in conduit `L15`, at capacity
for 850 steps (`results/tree_tests.md`). F1 accounts for 18 of the 30 largest what-if continuity errors
(`results/whatif_outliers.json`).

**Cause, found on 4 December 2026 (v1.3):** `kinwave_execute` solves the conduit's continuity
equation with the whole inflow offered and only afterwards credits the conduit with full flow
(`if ( qin > 1.0 ) qin = 1.0;`), so the outflow is computed for more water than the upstream node
gives up. Capping the inflow before the solve (option STRICT_KW) gives 0.000% at every inflow from
20 to 46 cfs; see [What causes F1 and F3](#what-causes-f1-and-f3-4-december-2026) below. The
September hypothesis, kept for the record: `kinwave_execute` sets a conduit's inlet area to full
when its inflow is at or above Qfull, and to the lower root of S(A) when the inflow is just
below. A circular pipe's S(A) passes Qfull at 82% depth and comes back to it at full, so a pipe
whose inflow hovers at capacity flips its inlet area by about 18% of the full area from one
step to the next, and `setNewLinkState` books the change in stored volume each time. The
per-link imbalance on `loop.inp` (below) sits in exactly such pipes. The sweep's sudden recovery
at 38 cfs is not explained yet.

The extension makes the regime easier to reach in one case: a loop recirculates flow into
pipes already near capacity. On `models/loop.inp` the routing continuity is −2.24%, and the
imbalance sits in the two equal pipes C1 and C2 that run at exactly full capacity (−4,902 and
−2,911 ft³ cumulative), while every node balances. It does not move with the 60-sweep cap
(tried 400) or the routing step (5, 2 and 1 s). The extension did not create the effect and
does not protect against it.

## F2. Kinematic wave results depend on the maths library

The same source compiled against glibc and against musl gives different KW results:

* gcc -O2, gcc -O0 and clang -O2 builds against glibc agree bit for bit.
* A musl build agrees with them for the first 241 of 360 one-minute report periods of
  `chain30.inp`, then differs on the recession: 1,844 of 20,160 stored values, by up to 1.9%
  (first difference measured in September: node 2 depth 0.3580 ft against 0.3548 ft, link 1
  flow 1.018 against 0.999 cfs).
* `chain34.inp` differs by up to 6.6%, `chain40.inp` by up to 1.8%.
* The wasm engines link wasi-libc, whose maths is musl's, and match the musl build byte for byte.
* Dynamic wave and steady flow gave identical results under both libraries on every model tried.

So a claim that two KW runs come from "the same engine" needs the libm named. That is why
this repository's wasm gate compares against native musl builds, and why
[VERIFICATION.md](VERIFICATION.md) says which build each number comes from.

## F3. Kinematic wave makes water in flat and nearly flat conduits

Found on 31 October 2026 while explaining the large continuity errors in the corpus what-if pass
(DYNWAVE models switched to KINWAVE, `docs/VERIFICATION.md`). One 1,000 ft trapezoidal channel
(5 ft deep, 2 ft base, 1:1 sides, n 0.014), a constant inflow for one day, stock 5.2.4 with
KINWAVE, musl build (`results/figdata.json`, `flat_channel`):

| Drop over 1,000 ft | 0.03 cfs | 0.3 cfs | 3.0 cfs |
|---|---|---|---|
| 0 ft (EPA's WARNING 04: minimum elevation drop used) | **−11.01%** | −5.57% | −3.10% |
| 0.1 ft | −2.48% | −1.08% | −0.54% |
| 1.0 ft | −1.21% | −0.50% | −0.22% |

The flatter the channel and the smaller the flow, the more water appears from nowhere. In the
what-if pass the same signature (conduits that never reach capacity delivering more than they
receive, in models where EPA writes WARNING 04) accounts for 11 of the 30 largest continuity
errors (`results/whatif_outliers.json`). The cause, found on 4 December 2026, is below under
[What causes F1 and F3](#what-causes-f1-and-f3-4-december-2026). On one of them, `XPSWMM/ATTEN.inp`,
it was shown directly: with its two forks removed, so that stock 5.2.4 will route it, stock
kinematic wave reports a continuity error of −21.86%, and swmm5-kw with the forks in place −20.96%
(`results/tree_tests.md`). `tools/conduit_balance.sh` builds the per-conduit accounting used to find this.

All three findings belong in a SWMM regression suite as invariants that stock 5.2.4 currently fails.

## F4. Kinematic wave loses water at a storage unit with a small plan area

Found on 4 December 2026 while running OWA's `user2.inp` under KINWAVE for v1.2. With its forks
and adverse conduits, user2 needs the extension to run at all, and then reports a routing
continuity error of **+15.4%**: water lost. The loss is not the extension's. Remove the six
junction forks (keeping the first conduit at each) and regrade the two adverse conduits, and
stock 5.2.4 routes the network under KINWAVE with **+19.45%**. The per-node balances put the loss
at user2's storage units (largest: `TW01350` 40.9%, `TW06010` 28.7%). 25 of its 28 storage units
have a plan area of 43.56 ft² (0.001 acre) over their lowest few feet (up to 20.2 ft) before they
widen; `TW06010` widens at 9.9 ft.

[`tests/findings/f4_small_storage.inp`](../tests/findings/f4_small_storage.inp) reduces it to
one such storage unit draining by one 4 ft pipe to an outfall, with an inflow held for two hours.
Stock 5.2.4, KINWAVE (`build/kw/stockseq`):

| Inflow held | Inflow (ac-ft) | Outflow (ac-ft) | Routing continuity |
|---|---|---|---|
| 50 cfs | 12.396 | 9.292 | **+25.04%** |
| 150 cfs | 37.189 | 30.737 | +17.35% |
| 300 cfs | 74.377 | 72.989 | +1.87% |

A diagnostic build at the end of `updateStorageState` shows where it goes: summed over the 50 cfs
run, the storage unit's new volume is 132,302 ft³ lower than the volume implied by the flows its
outlets then actually take, against 135,210 ft³ lost in the report (98%). The likely mechanism,
not yet traced line by line: the volume equation uses the outflow at the iteration's previous
depth estimate; the outlet then takes the flow at
the new depth, and on a 43.56 ft² unit the two differ every step. Raising the iteration limit
from 10 to 1,000 and tightening the tolerance from 0.005 ft to 1e-7 ft changed user2's tree from
+19.45% to +18.96%, so it is not a matter of too few iterations. The fix belongs in
`flowrout.c`'s storage update, which the extension does not touch.

**Traced, 15 December 2026.** The Lean model of swmm5-transport (SWMMBobSWMM6/swmm5-transport-lean,
`Storage.run_residual`, stage 3) proves the mechanism above, and an instrumented engine closes it to the
cubic foot: over a run, a storage unit loses half the summed difference between the outflow its volume
update used (`getStorageOutflow` at the last iteration's depth, `flowrout.c`
`v2 = vFixed - 0.5 * getStorageOutflow(i, j, links, dt) * dt;`) and the outflow its links then took and
booked, plus half the change in booked net inflow from the first step to the last. On
`Training/Exercise8_SurchargedWeirs` (two units of 2 ft² plan area) that is 246,340.709 and
300,237.613 ft³, the run's whole routing continuity error.

## What causes F1 and F3 (4 December 2026)

Found while building engine v1.3's STRICT_KW option, on an outside suggestion that F1 came from the
inflow clamp and F3 from the reported storage weights. The first was right; the second was not.

`kinwave_execute` solves, for one conduit and one step, normalised by full area and full flow,

```
dxdt·[WT·(aout − a2) + (1 − WT)·(ain − a1)] + WX·(qout − qin) + (1 − WX)·(q2 − q1) + q3 = 0
```

with WT = WX = 0.6 and the inlet area set from the inflow by normal flow, `ain = A(qin)`. Summed
over a run the storage terms telescope to `WT·aout + (1 − WT)·ain` and the flow terms to the flows
the nodes booked, so the scheme conserves water exactly, provided four things hold. In stock 5.2.4
none does:

1. **F1.** The equation is solved with the inflow offered; the conduit is credited with full flow
   only afterwards (`if ( qin > 1.0 ) qin = 1.0;` after the solve). Water made at the rate
   WX·(offered − full).
2. **F3.** On a conduit's first wet step the inlet area jumps to A(qin), and (1 − WT)·A(qin) of the
   conduit's length is more water than one step's inflow brings. `solveContinuity` finds no root
   (`f(0) = C2 > 0`), returns −3, and the outflow is set to zero with the inlet area left where it
   is. The difference is made. In the flat 1,000 ft channel at 0.03 cfs it is 285.4 ft³ in one step,
   which is the whole −11.01% (285.5 ft³ of the day's 2,592). The flatter or longer the conduit,
   the larger A(qin)·L against one step's inflow.
3. **Everywhere, a little.** The root is found to 0.001 of full area (`EPSIL = 0.001`), and the
   balance residual is `dxdt·WT/WX` times the area error, with `dxdt = L/Δt · Afull/Qfull`. It is
   the 0.1% to 0.3% that stock reports on networks that are neither flat nor at capacity
   (+0.124% on `chain30.inp`).
4. **At the end of a run.** The reported volume is `0.5·(a1 + a2)`; the conserved one
   `0.6·a2 + 0.4·a1`. They differ only while a conduit's two ends differ, as in a long pipe still
   filling when the run stops.

Measured with `tools/v13_features.py` (native musl build):

| Case | Stock 5.2.4 | STRICT_KW | KW_STORAGE | Both |
|---|---|---|---|---|
| Chain, 37.5 cfs (F1) | −10.181% | 0.000% | −10.181% | 0.000% |
| Chain, 30 cfs | +0.124% | 0.000% | +0.124% | 0.000% |
| Flat channel, 0 ft drop, 0.03 cfs (F3) | −11.013% | 0.000% | −11.013% | 0.000% |
| `loop.inp` (swmm5-kw, HEAD + loops) | −2.245% | 0.000% | −2.245% | 0.000% |
| One 20,000 ft, 3.5 ft pipe, 5 cfs, stopped at 6 h | −25.499% | −0.963% | −25.047% | −0.002% |
| The same, stopped at 24 h | −6.263% | 0.000% | −6.263% | 0.000% |

The long pipe is F3 at length: stock reports −85.5% after two hours. Dynamic wave on the same pipe
reports −14.2% at six hours.

STRICT_KW closes all three of the first leaks (the cap before the solve; for −3, zero outflow and
the inlet area lowered to what the balance allows; for −2, the outflow that balances; the root to
1e-10); KW_STORAGE the fourth. The cost: a one-cell conduit that must fill before it passes water
reaches its outlet later. On the 20,000 ft pipe the outflow passes half the inflow at 230 minutes
with STRICT_KW, 145 under stock kinematic wave and 160 under dynamic wave; on a 1,000 ft pipe at 15,
10 and 10 minutes (five-minute report steps). Stock arrives on time with water it made. Both options
are off by default.
