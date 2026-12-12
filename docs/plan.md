# Plan: negotiation strategy upgrade (phases 78–82)

Source: `docs/strategy_ideas.md`. Picked by the user on 2026-12-12: #1+#12, #11, #8, #15, #3, #5/#7,
#9/#10, #13. Not picked: #2 (never offer above the accept line, which is 75% of the client's max) and
#4 and #14 (not offered this round).

## Order and why

The strategy eval comes first. Every later change to the price logic is judged against its baseline,
with a rule written before the run. The phases touch the same files (`ladder.py`, templates), so they
run in sequence. Only the bug phase 78b runs in parallel with 78.

| # | What | Main files | Runs |
|---|---|---|---|
| 78 | **Strategy eval (#15).** A new sim haggle style `bluffer`: it says "minimum X" first, then moves. A report per haggle style (easy, holder, stepper, staller, bluffer) gives settle rate, average settled % of balance, turns to settle, handoff rate and handoff reasons. A baseline is committed. | `sim/haggle.py`, `eval/strategy_report.py` (new), `docs/eval/strategy_<date>/` | first |
| 78b | **Bugs.** The 65 → 59% CONFIRM bug (keep `confirmed_bp` when terms are revised), BB-5 (a "yeah" quote inside a refusal), BB-4 ("one more time, please?" read as unclear), BB-1 ("forty five point five" read as 5%). Fixing each one flips its black-box xfail into a pass. | `app/agent/policy/cascade.py`, `app/agent/nlu/` | parallel with 78 |
| 79 | **Quick fixes.** #1+#12: the first firm ask above the line gets a veiled warning plus our standing offer, and only a repeat hands off (this applies on the opening number too). #11: the last ladder step says "This is the best I can do today." #8: prefer a multiple of 5% when a legal one lies within 2 points *below* the computed counter (we never round up). | `app/agent/policy/ladder.py`, `moves.py`, `state.py` | after 78, 78b |
| 80 | **Concession shape and term trades.** #5: the steps shrink (half, then a third, then a sixth of the gap). #7: the anchor moves toward the midpoint when the rep opens near the line. #3: when the rep is firm above the line, offer one term trade (fewer payments or a sooner start, scored by the engine) for a lower %. | `ladder.py`, `cascade.py` (`_term_alt_action`) | after 79 |
| 81 | **Reasons in replies (#9/#10).** The policy attaches a PUBLIC reason code to counters (`program_budget`, `fast_recovery`, `few_payments`, `early_start`). NLG phrases it without digits; terms come from public facts only. | `app/agent/policy/moves.py`, `app/llm/prompts.py`, `config/nlg_bank.json` | after 80 |
| 82 | **Conditional offers (#13).** A new NLU act `conditional_offer` (pct, plus a condition such as max payments, first-date-by or lump sum). Code checks the condition in the engine, then accepts it, counters inside it, or declines. | `app/domain/nlu_types.py`, `app/agent/nlu/`, `app/llm/prompts.py`, `ladder.py`, `eval/scripted_calls/` | last |

## Adoption rule for 79 and 80 (written before any run)

On the offline oracle strategy eval, same seed, compared with the 78 baseline:
- Settle rate is at least the baseline. On `bluffer`, it is strictly higher (that is the point of 79).
- The average settled % of balance rises by no more than 1 point over all styles.
- There are no new handoff reasons, and the oracle eval thresholds still PASS.

If the rule fails, the change stays behind a config flag, and the result is recorded as it is.

## Rules that hold in every phase

- The code decides every number, from the feasible grid. A spoken number only ever comes from
  `Fact.render()`.
- The warning and the reasons never reveal the line, the max, or client finances (the private-value
  scan test still covers this).
- Each behaviour change gets an oracle or scripted-call test, plus a PROGRESS note.
- Black-box tests in `tests/blackbox/` must not XPASS by accident.
- Decision D30 (no stretch above the line, plus this plan) goes into `docs/history/DECISIONS.md`.

## Open decisions (defaults used unless you change them)

1. **Warning wording (79):** "That's well beyond what I can agree to on this call. We're still at
   {our_offer}. Is there any room to come down?"
2. **Rounding (79):** round down to a multiple of 5% only when it costs us 2 points or less. Otherwise,
   use the exact counter.
3. **Term trade (80):** at most one per call. It is never offered after CONFIRM.

## Tests (pinning new behaviour only)

- **79:**
  - Firm above the line → warning. Firm again → handoff.
  - Warning → the rep moves below the line → normal ladder.
  - Opening firm number above the line → warning, not a handoff.
  - The final step carries the "best I can do" template.
  - A counter of 47 → 45 when 45 is legal. 53 stays 53 when no multiple of 5 is legal within 2 points.
  - A scripted call replaying today's transcript (6 payments, $120 min, even, 78 → "minimum 75").
- **80:**
  - The step sizes shrink.
  - The anchor rule at the near-line opening.
  - Term trade offered once, engine-feasible, never repeated.
- **81:** reason code present; the private-value scan passes; there are no digits in NLG output.
- **82:** Haiku scripted calls for "sixty if paid in three", for a feasible condition and an infeasible
  one.
