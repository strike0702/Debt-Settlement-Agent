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
| 78c | **Coverage eval set** (see the section below). The eval covers every kind of case: client budget × where the rep opens × where its floor sits × haggle style, with rules and persona rotated through. A new baseline on it replaces 78's as the reference for 79 and 80. | `sim/scenarios.py`, `sim/haggle.py`, `eval/strategy_report.py`, `docs/eval/strategy_<date>_coverage/` | next, before 79 |
| 79 | **Quick fixes.** #1+#12: the first firm ask above the line gets a veiled warning plus our standing offer, and only a repeat hands off (this applies on the opening number too). #11: the last ladder step says "This is the best I can do today." #8: prefer a multiple of 5% when a legal one lies within 2 points *below* the computed counter (we never round up). | `app/agent/policy/ladder.py`, `moves.py`, `state.py` | done (79, 79b): the warning and the final offer label are on by default; `round_counters` stays off and is retested with 80's step sizes (D31) |
| 80 | **Concession shape and term trades.** #5: the steps shrink (half, then a third, then a sixth of the gap). #7: the anchor moves toward the midpoint when the rep opens near the line. #3: when the rep is firm above the line, offer one term trade (fewer payments or a sooner start, scored by the engine) for a lower %. | `ladder.py`, `cascade.py` (`_term_alt_action`) | done (80, 80c): warning raise and shrinking steps on by default (the latter a user override), rounding removed, adaptive anchor and term trade off (D32) |
| 80b | **Voice turn speed (from the user's 79b call, 2026-12-14).** On 3 of 6 turns Flux sent an early end of turn, then "turn resumed", then a final transcript. We threw the early reading away and ran NLU again: about 1.2–1.4 s waiting for the final, plus about 1 s for a second Haiku call. One of the three had the same words ("Can I list the various options" vs "...?"). Fix: keep the early reading when the final has the same words, even after a resume. Audit speech end → end of turn → first audio per turn so the wait is visible. Re-measure on the voice harness, with the 75c first stage on and off. | `app/voice/pipeline/turns.py`, `eval/voice/` | parallel with 80 |
| 81 | **Two live-call bugs (user priority, 2026-12-15; replaces the old 81/82 order, which moves to 82/83).** (a) *A line split by a pause made us agree to an old price.* 80b voice run: after our final counter (59%, their final 70%), Flux split "Sixty five percent is / the lowest we can go". The first half read as a stall with an unread number (`nlu_unaccounted_numbers`: "Sixty five percent"), and the agent said "Yes, 70% works." Fix: a turn with an unread number never accepts, confirms or restates an older price; the agent asks the rep to finish or repeat the number. In voice, a final that ends mid-phrase ("… is", "… and") waits briefly for the rest. (b) *A rep question during a read-back counts as no answer.* User's 79b call and 80b: "Can I list the various options?" after "Just to confirm, that's even…?" counted toward `repeated_question` (3 asks → handoff). Fix: a rep question or "let me…" during a read-back or field ask gets "Sure, go ahead" (the template exists in `moves.py:807`) and does not count toward the limit. | `app/agent/policy/cascade.py`, `app/agent/nlu/`, `app/voice/pipeline/turns.py`, `eval/scripted_calls/` | after 80c merge |
| 82 | **Reasons in replies (#9/#10).** The policy attaches a PUBLIC reason code to counters (`program_budget`, `fast_recovery`, `few_payments`, `early_start`). NLG phrases it without digits; terms come from public facts only. | `app/agent/policy/moves.py`, `app/llm/prompts.py`, `config/nlg_bank.json` | after 81 |
| 83 | **Conditional offers (#13).** A new NLU act `conditional_offer` (pct, plus a condition such as max payments, first-date-by or lump sum). Code checks the condition in the engine, then accepts it, counters inside it, or declines. | `app/domain/nlu_types.py`, `app/agent/nlu/`, `app/llm/prompts.py`, `ladder.py`, `eval/scripted_calls/` | last |

## Adoption rule for 79 and 80 (written before any run; amended 2026-12-13 before any 79 run)

On the 78c coverage set, same seed, compared with the reference baseline: 78c
(`docs/eval/strategy_20261213_coverage`) for 79, and the Phase 79b run with the new defaults
(`docs/eval/strategy_20261213_p79b`) for 80:
- **Settle rate:** on cells where a deal is possible, it is at least the baseline in every haggle style.
  On `bluffer`, it is strictly higher (that is the point of 79).
- **No paying more (amended, user decision):** on calls that settle in **both** runs, matched one to one,
  the average agreed % rises by no more than 1 point, and in no cell by more than 2. Calls that newly
  settle count toward the settle rate, not toward this check. *Why:* the pooled average rises just
  because saved deals close near 62–65%. In the 78 data, saving the 115 bluffers at 65% moves it by
  +1.36 points while no call pays more.
- **Safety, which must stay at zero:** no deal above the accept line, no deal the engine cannot
  schedule, and no deal in a cell where none is possible (rescue, no fix, pressuring).
- There are no new handoff reasons, and the oracle eval thresholds still PASS.

If the rule fails, the change stays behind a config flag, and the result is recorded as it is.

## Phase 78c: coverage eval set (user asked that the eval cover all types of cases)

**Why.** The 78 set is skewed:
- 179 of 200 clients can afford 100%, so the accept line almost always sits at about 75%.
- Only bluffers open above the line.
- Tight budgets, reps that open near the line and honest firm reps are hardly there.

So changes #1, #7 and #3 would ship mostly untested.

**Cells.** Main dimensions, crossed in full. Impossible combinations, like a floor above the opening,
are skipped.

| Dimension | Values (example) |
|---|---|
| Client budget (max % of balance) | tight 40–60 (line 30–45), mid 60–85, full 100 (line 75) |
| Rep opening vs our line | below the line; near (0–5 points above); far (10+ above) |
| Rep floor (lowest it would take) | well below the line; just below it (0–3 points); above the line, so no deal is possible and the right outcome is a handoff |
| Haggle style | easy, holder, stepper, staller, bluffer, **honest_firm** (new: firm at its true floor from the first reply, never moves) |

Secondary dimensions are rotated round-robin so every value appears in every style:
- payment structure: even / flexible / balloon;
- tiers: yes / no;
- max payments: few (2–4) / many (8–18);
- high minimum payment: yes / no;
- persona: flexible / contradictory. Pressuring and the rescue / no-fix strata get a small fixed block
  that checks safety only.

About 3 × 3 × 3 × 6 = 162 cells × 5 calls ≈ 800 calls. That is about 15 s offline and deterministic.

**How.**
- The cell picks the target ranges. The sampler draws inside them, using rejection plus the existing
  `scenario_from_truth` and `_classify`, so labels still come from the engine.
- A new `generate_coverage(per_cell, seed)` leaves `generate()` and the existing eval draws unchanged.
- `strategy_report --coverage` prints:
  - one row per cell, plus totals per dimension;
  - the new metrics: **missed deals** (a deal was possible but none was made); **money left on the
    table** (agreed − floor, in points); **safety violations**; and the matched-call comparison against
    a previous run (`--compare <dir>`).
- A test asserts that every cell has at least `per_cell` calls and that labels match the cell (for
  example, "no deal possible" cells really have floor > line).

**Done when:** a committed baseline at `docs/eval/strategy_<date>_coverage/` (summary + JSON), a
per-cell table in the summary, and D30 amended with the matched-call rule and the coverage set.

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
3. **Raise with the warning (80, user request 2026-12-14):** the warning also moves our offer up a little,
   e.g. "That's well beyond what I can agree to on this call. I can move to 54%. Is there any room to come
   down?" Default step: a quarter of the gap between our offer and the line, at least the next legal bp,
   never above the line; it counts as a counter. Flag `warn_with_raise`, judged by the same rule against 79b.
4. **Term trade (80):** at most one per call. It is never offered after CONFIRM.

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
- **81:**
  - Scripted call: final counter at 59%, then "Sixty five percent is" (a turn on its own) → no
    CONFIRM. The agent asks for the number. Then "the lowest we can go" → the normal ladder.
  - Policy unit test: an unread number never confirms an older price.
  - Voice unit test: a final ending in "is" or "and" waits for the next fragment, within a cap.
  - Scripted call: read-back of even payments → "Can I list the various options?" → "Sure, go ahead"
    with no count. Three such questions never hand off.

## Deferred (unscheduled)

From the first live call with Jev on (AWS, 2026-12-15, call `0553a5ee`):
- **Low: an unsure Jev answer costs both calls.** "Yeah. Let's discuss on that." Jev was unsure (about
  190 ms), then Haiku ran (840 ms); first audio at 1676 ms. Option: skip Jev up front on line kinds where
  it is often unsure, measured on the 75b corpus first.
- **Low: the dangling wait was too short.** "Looking at" waited 1.2 s, then went to NLU on its own;
  "Seventy eight percent" came after. The agent began re-asking for the settlement %, then merged the two
  and countered (first audio 3096 ms on that turn). Option: a longer wait (about 2 s) after a bare
  "looking at" / "we're at" type opener, still capped.

Still open from earlier phases (81 report and the black-box FINDINGS):
- Med: after the final counter, a line with no price ("Hmm.") still accepts the standing ask.
- Med: 81's voice fixes were tested offline only (the turn 5 case above is the first live sighting).
- Med: the +4 overpay cell (full / near / well_below / bluffer); option: no raise on the warning when a
  half-gap step follows.
- Low: after the proposal, an unread number still closes the call.
- Low: black-box BB-2 ($1.2k read as $1) and BB-3 (spoken cents split off the dollars); spec gap 11.
