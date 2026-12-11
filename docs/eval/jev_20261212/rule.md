# Adoption rule (from the phase prompt; saved before any scored run)

The two-stage path is recommended only if, with Haiku as stage 2:

- a. scripted calls: every expected move holds (same count as main, all turns);
- b. held-out negotiation: stance and terms >= Haiku-alone - 0.02 each;
- c. filler false accepts 0 and no false end_call on the filler / no-act lines;
- d. end-to-end NLU p50 at least 30% lower than Haiku alone.

If any fails, the result is recorded as it is and nothing is enabled. Even on a pass nothing is
enabled; the user decides.

## How each criterion is measured (the rule does not say; fixed here, also before any scored run)

- **d** uses the main corpus, as in NLU_PLAN's earlier rules: the median over lines that made a live
  call, Jev time plus Haiku time when both ran. The same figure is reported for the held-out set and
  the scripted calls, but does not decide.
- **c** counts the main-corpus lines tagged `filler` (31) and the lines labelled with no act (25).
- The main corpus now has 205 lines: Phase 73 added 12 `repeat` lines to the 193 in the prompt. All
  205 are run; the 193-line figure is given too.
- **Detail accuracy** needs labels the corpus lacks for question topic and end-call kind. They are in
  `detail_labels.json`, written by the implementer before any scored run, main corpus only.
- **Thresholds** are chosen on the main corpus: the widest coverage at which no gated main line has a
  wrong act or detail. They are then committed before the held-out and scripted runs.
