# Decisions that are Bob's

Open: 2 to 4 and 8. Decided: 1, 5, 6, 7 and 9 to 11, struck through with the date and what was chosen.

1. ~~**Runtime switch or `.inp` keyword.**~~ Decided 4 December 2026: a comment line in
   `[OPTIONS]`, `;;KW_OPTIONS SPLIT=HEAD LOOP=ON REVERSE=OFF FEATURES=...`, read by engine v1.3 and
   skipped as a comment by stock EPA SWMM, so one file runs in both and says how it wants to be
   run. A value the caller sets still wins. The runtime switches stay. A real keyword such as
   `NODE_SPLIT` (the August 2026 SWMM6 plan) was not taken: stock 5.2.4 stops on an unknown
   `[OPTIONS]` keyword with ERROR 205, so a file with one would no longer run in stock EPA SWMM.
2. **Version stamp.** The report header still says Build 5.2.4. `5.2.4-kw` would tell a reader
   of the report which engine wrote it, beyond the `KW/SF extension` block. (11 December 2026:
   the v1.2.1 AREA fix is folded into v1.3, whose block says v1.3; branch `v1.2.1` is v1.2 plus
   the fix, its block still saying v1.2 until Bob numbers it.)
3. **Default rule.** The original ask (13 August 2026) was an AREA split. HEAD became the default
   because Claude recommended it; it has not been confirmed. On `split.inp` the two nearly agree:
   peak flows of 14.78 and 5.49 cfs under HEAD, 14.78 and 5.66 under AREA, against 14.27 and
   5.73 under dynamic wave. They will differ more below capacity.
4. **App default.** The Kleinian SWMM app turns the extension ON by default; the engine's default
   is OFF. `dist/swmm5-kw.html` runs both engines side by side and starts with HEAD and loops on.
5. ~~**Apply the HEAD overshoot fix (v1.1).**~~ Decided 31 October 2026: applied, together with the
   fix for capped outlets past the 64th, as engine v1.1. Apps that embed `swmm524kw.wasm` need the
   new file (sha256 `8d57faa0…`); Kleinian SWMM v1.4.0 already has it ([DESIGN.md](DESIGN.md),
   "Defects fixed in v1.1").
6. ~~**Weirs, orifices and outlets leaving a junction; adverse conduits (v1.2).**~~ Decided
   4 December 2026: a junction may split among conduits, weirs, orifices and outlets, using SWMM5's
   own regulator equations ("do the same as in swmm5"); adverse slopes stay refused by default;
   and, on Bob's choice, an opt-in switch reverses adverse conduits as dynamic wave does
   ("flip the upstream and downstream so the flow stays positive"), reporting their flow
   negative in the drawn direction. Apps that embed `swmm524kw.wasm` need the v1.2 file
   (sha256 `da1db78e…`).
7. ~~**A regulator junction ignores the split rule.**~~ Decided 4 December 2026: keep it. A
   junction with a weir, orifice or outlet among its outlets is allocated by the common level (HEAD's
   idea, with each regulator's own equation) in every split mode, because a weir has no full-flow
   capacity or flow area for CAPACITY or AREA to use. CAPACITY and AREA therefore run every network
   HEAD runs, and the report says the common level was used ("every split mode"). The other choice,
   refusing such a junction under CAPACITY and AREA, was not taken.
8. **How high the level may rise.** v1.2 lets a regulator junction's level reach the node's full
   depth plus its surcharge depth, then leaves the rest at the node (flooding). A weir crest set
   above that never flows, as under dynamic wave, where the node would flood first.
9. ~~**Reversal is all or nothing.**~~ Decided 4 December 2026: keep it all or nothing.
   `swmm_setKwReverse(1)` reverses every adverse conduit, exactly as SWMM5 dynamic wave does, and
   off (the default) keeps ERROR 115. Under kinematic wave a reversed conduit carries water only
   from its new upstream end, so the switch suits a conduit digitised backwards (the test
   `adverse_backwards.inp`) and not a reach whose bed rises locally while the water still runs
   downstream (user2's river reaches `TW01210` and `TW01230` then carry water upstream; user5's
   channel `704chan` closes a loop with `704pipe`). A per-conduit choice was not taken; if it is
   ever wanted it belongs with the `.inp` keyword of decision 1.
10. ~~**The v1.3 options.**~~ Decided 4 December 2026: every one is opt-in (`swmm_setKwFeatures`,
    `KWFEATURES`, or the `FEATURES=` word of the comment line), so that v1.2's settings give v1.2's
    bytes in v1.3 (830 run pairs on 29 networks, `tools/v13_null.py`; two now differ by the v1.2.1
    AREA fix folded in on 11 December, OWA user2 under STEADY and AREA). None is on in the engine's
    default, and the app starts with all of them off.
11. ~~**A screening mode for adverse conduits.**~~ Decided 4 December 2026: add it, opt-in, as
    FLAT: a conduit no longer than 10 ft passes its inflow straight through, a longer one ending at
    an outfall (or any longer one, with reversal off) gets a 0.001 grade in the direction drawn.
    The 10 ft and 0.001 are Claude's defaults, settable by `swmm_setKwFlat` or `FLAT_LENGTH=` and
    `FLAT_SLOPE=`, and not yet confirmed by Bob.
