# spec

The ratified specification and its decision records.

| File | What it is |
|---|---|
| [`target-spec.md`](target-spec.md) | The target specification: target, fallback and stretch tiers, one row per parameter, each with min / typ / max, grading condition, corner set and external parts |
| [`decision-records/0001-ratify-target-spec.md`](decision-records/0001-ratify-target-spec.md) | Ratifies the spec; records the electromigration budget method, the thick-MetalTop rule coverage in `klt`, the control and stability method, and the adopt-or-keep decisions on the same-PDK siblings |
| [`decision-records/0002-pdk-variant-pins.md`](decision-records/0002-pdk-variant-pins.md) | Relates the spec's `gf180mcuA` PDK pin to the simulation pin `gf180mcuD`: which results depend on which variant. Superseded by 0012 (the model files differ between the two revisions) |
| [`decision-records/0003-control-rail.md`](decision-records/0003-control-rail.md) | Fixes the 3.3 V control rail: a dedicated VIN-fed linear regulator, the supply range every adopted sibling sees, and the quiescent accounting against R9 |
| [`decision-records/0004-error-amplifier-gbw.md`](decision-records/0004-error-amplifier-gbw.md) | Proposed (not ratified): error-amplifier GBW against the type-III compensator, options and the decision requested (issue #82) |
| [`decision-records/0005-ocp-trip-below-r16-minimum.md`](decision-records/0005-ocp-trip-below-r16-minimum.md) | Proposed (not ratified): the Ron-sense current limit trips below the R16 minimum, options and the decision requested (issue #77) |
| [`decision-records/0006-pwm-set-pulse-vs-comparator-delay.md`](decision-records/0006-pwm-set-pulse-vs-comparator-delay.md) | Proposed (not ratified): PWM latch set pulse as short as the comparator delay, options and the decision requested (issue #77) |
| [`decision-records/0007-deadtime-detector-vs-corner-vth.md`](decision-records/0007-deadtime-detector-vs-corner-vth.md) | Recorded (no ratified row changed): the gate-level dead-time detector is a 0.5 V screen; R14 grades at the corner's Vth (issue #123, sf/125 C) |
| [`decision-records/0008-ea-input-common-mode.md`](decision-records/0008-ea-input-common-mode.md) | Proposed (not ratified): move the error-amplifier input common mode into the op-amp's 1.20 - 2.70 V range; R4 and start-up closure stay conditional on three open items (issue #131) |
| [`decision-records/0009-max-step-gates-graded-rows.md`](decision-records/0009-max-step-gates-graded-rows.md) | Recorded (no ratified row changed): the §0.4 max-step rule gates every graded row — a step violation is no value, not a pass; soft-start's R15 `fail` and R13(c)'s withheld count (issue #161) |
| [`decision-records/0010-r13c-accounts-for-every-withheld-unit.md`](decision-records/0010-r13c-accounts-for-every-withheld-unit.md) | Recorded (no number on record changed; R13(c)'s entitlement to read `pass` is narrowed): R13(c) counts every unit it withholds from its table, by reason, and reads `not_demonstrated` whenever any unit was withheld (issue #171) |
| [`decision-records/0011-device-stress-step-gate.md`](decision-records/0011-device-stress-step-gate.md) | Recorded (no number on record changed): 0009 §2 extended to device-stress — the §0.4 whole-run max-step rule gates R2/R14, a step violation is no value, not a pass; corrects 0009 §5's claim that no collector checks the edge-window rule (issue #170) |
| [`decision-records/0012-dispatch-simulation-pdk.md`](decision-records/0012-dispatch-simulation-pdk.md) | Recorded (no ratified row changed): supersedes 0002 — the model files differ between the simulation pin (`gf180mcuD` @ `c6d73a35…`) and the layout / spec pin (`gf180mcuA` @ `f6eeac7d…`); both are kept, and `sim/setup-pdk.sh` provisions the simulation pin next to a worker's own revision (issue #345) |
| [`decision-records/0013-density-rule-scope.md`](decision-records/0013-density-rule-scope.md) | Proposed (not ratified): the native deck's `M1.4`, `M2.4`, `M3.4`, `PL.8` and `DCF.1b` density findings as chip-assembly rules, with the values on this layout and what an integrator must do (issue #403) |
| [`../reuse.lock.json`](../reuse.lock.json) | The pinned sibling references behind the adopt-or-keep table |

A change to a ratified number needs a new decision record in
`decision-records/`; agents do not relax a row to make a result pass.
