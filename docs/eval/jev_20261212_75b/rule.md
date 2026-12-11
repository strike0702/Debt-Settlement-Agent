# Adoption rule (from the phase prompt; saved before any run)

On Claude Haiku 5.5 as fallback (pinned providers `docs/eval/nlu_haiku_20261008/providers_haiku.yaml`,
profile `claude_haiku_nlu`), `semantic_jev` is recommended only if:

- a. scripted calls: every expected move holds (all turns);
- b. fresh held-out set: stance and terms >= Haiku-alone - 0.02 each;
- c. filler false accepts 0, and the new path adds no false `end_call` (lines where Haiku alone has
  none);
- d. NLU p50 (end to end, incl. embedding + Jev + any fallback) at least 30% lower than Haiku alone,
  on the main corpus and on the fresh held-out set;
- e. mean cost per line lower than Haiku alone;
- f. NLU p95 no more than 400 ms above Haiku alone.

Even on a pass, nothing is enabled on any profile; the user decides.

## How each criterion is measured (the rule does not say; fixed here, also before any run)

- **b** uses `tests/nlu_heldout_p75b.jsonl` (43 lines, committed with this file, never tuned on).
  Terms are scored on the lines that have terms, as in Phase 75.
- **c** filler false accepts: lines tagged `filler`, main corpus and held-out. False `end_call`: any
  line of either set with no `end_call` label where the new path ends the call and Haiku alone does not.
- **d, f** use wall-clock time around `analyze`, one line at a time in both arms, no cache, over the
  lines no code fast path answers (the same lines in both arms). Model load and one warm-up call are
  left out. **f** must hold on both sets.
- **e** is Haiku plus Jev cost divided by those same lines, and must hold on both sets.
- One run per arm. The examples, the wording and the thresholds are tuned on the main corpus only,
  then committed before the held-out and scripted runs.
- "Semantic only" is a report row and cannot be recommended in this phase.

## Frozen after tuning on the main corpus, before the held-out and scripted runs

- Examples: `config/nlu_exemplars.yaml`. Wording: `OPTIONS` in `app/agent/nlu/semantic_stage.py`.
- `ChoiceThresholds`: k 4, clear 0.70, strict 0.90, fit 0.40, fit_strict 0.60, skip_margin 0.02,
  min_price_bp 1000. "Semantic only" row: similarity 0.80, margin 0.08.
- How `clear` was chosen: at every setting tried, Jev misread no more of the decided lines than Haiku
  did on the same lines (Phase 75's Haiku run). 0.70 decides 101 of the 200 lines, with two misreads
  Haiku does not make (c10, c15) against four only Haiku makes. 0.85 would have none of its own but
  decides 91. 101 of 200 is just over half, so the main-corpus median (criterion d) sits on an edge:
  a few lines either way decide it. The held-out set is the fairer test of d.
