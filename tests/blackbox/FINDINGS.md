# Black-box findings

Written 2026-12-12 from `spec/`, `stubs/` and `data/` only. No implementation code was read; every observation
below comes from calling the public functions or scripted calls through `run_bb.sh`.

## Findings

Each open finding has a strict `xfail` test that will fail the suite once the behaviour is fixed (remove the mark then).

### BB-5. A filler "yeah" inside a long refusal is kept as an acceptance (High)

**Fixed** (2026-12-12): the implementation was updated; the xfail mark is removed.

- **Spec:** README, "The model's reading is untrusted input": a short "yeah" only counts as acceptance when it is
  most of the line.
- **What happens:** rep says "Yeah, I hear you, but my manager wants to see a lot more than that on this account."
  If the model returns `respond_to_offer: accept` quoting only "Yeah", `verify_acts` keeps it. In a scripted call
  with that reading the agent went on to "49% works for us" and read out a schedule.
- **Limits:** it needs a wrong model reading, the price is still one we offered, and the rep must still confirm
  the schedule. Fillers read correctly by the model are not affected.
- **Test:** `test_nlu_verify.py::test_short_yeah_in_a_long_line_is_not_acceptance`

### BB-1. Spoken decimal percentages are read as a different percentage (Med)

**Fixed** (2026-12-12): the implementation was updated; the xfail mark is removed.

- **Spec:** DECISIONS D14: every amount is confirmed against the rep's own words, to guard against misread numbers.
  ADR 6: `post_verify` never lets a wrong number through.
- **What happens:** `extract_tokens("forty five point five percent")` gives count 45 and **5%**;
  `"forty-two and a half percent"` gives count 42 and **1%**. A model reading of 5% for the first line is verified.
- **Limits:** a correct model reading (45.5, 42.5) also passes, so this bites only when the model errs too. "45.5%"
  in digits is read correctly.
- **Tests:** `test_numbers.py::test_spoken_decimal_percent_is_not_another_percent`,
  `test_numbers.py::test_spoken_half_percent_is_not_one_percent`,
  `test_nlu_verify.py::test_misread_decimal_percent_is_not_confirmed`

### BB-4. "One more time, please?" is not taken as a repeat request (Med)

**Fixed** (2026-12-12): the implementation was updated; the xfail mark is removed.

- **Spec:** DECISIONS D24: a `repeat_request` says the last move again. It was added because the agent asked a rep
  who had not heard it to "say it another way".
- **What happens:** even with the correct `repeat_request` act, the agent answers "Sorry, I did not quite catch
  that. Could you say it another way?" (`CLARIFY/unclear`). "Say that one more time please?" and "Come again?" work.
- **Test:** `test_negotiation.py::test_one_more_time_is_a_repeat_request`

### BB-2. "$1.2k" is read as $1 (Low)

- **Spec:** D14 as above. ADR 2 names "$1.2k" as a form people use for $1,200.
- **What happens:** `extract_tokens("$1.2k")` gives $1.00, while `"1.2k"` without the dollar sign gives $1,200.
- **Limits:** in a price line ("We'd take $1.2k total") both the $1,200 and the $1 readings are dropped, so the
  rep's number is lost, not misused.
- **Test:** `test_numbers.py::test_money_with_a_k_suffix`

### BB-3. Spoken cents are split off the dollars (Low)

- **Spec:** D14 as above. `rule_replies.money_words` produces "twenty-five dollars and fifty cents" as the app's own
  spoken form.
- **What happens:** the reader returns $25.00 plus a loose count of 50, not $25.50.
- **Limits:** a correct model reading with cents still passes verification.
- **Test:** `test_numbers.py::test_spoken_dollars_and_cents_round_trip`

### BB-6. The loop guard hands off before the third raise (Med)

**Fixed** (2026-12-15): the implementation was updated; the xfail mark is removed.

- **Input:** `easy_deal`, the rep answers 70% every time (our limit is 75%).
- **Expected:** D32: the third raise reaches the lower of their ask and our limit, so our offer gets to 70%, a deal.
  The user confirmed (2026-12-15) that the raises come before any loop-guard hand-off.
- **Actual:** 49, 49 (hold), 59, 66, then `ESCALATE` with reason `no_progress` on the fifth 70%. The same at 74%.
- **Test:** `test_negotiation.py::test_repeated_price_below_the_line_gets_every_raise` (60%, 70%, 74%).

## Spec gaps

The spec does not settle these, so no test asserts them.

1. **Cushion and today's balance.** With $0.04 in the account today and a $0.05 cushion, a plan that stays above
   $0.05 from the first draft on reports `cushion_kept=True`. ENGINE.md says "at every point"; the `Problem.pre_min`
   docstring suggests only dates with ledger events count. `test_soft_cushion_contract` skips these cases.
2. **"no one" and "one more".** Both are in `ONE_ALLOWLIST_PHRASES`, yet `extract_tokens` returns a count of 1 for
   them ("one moment" and "one second" return nothing). The stub does not say whether the list applies to the rep's
   line or only to our own templates. "No one here can go lower than seventy" reports an unclaimed "one".
3. **Unlisted spoken forms.** "twelve fifty" reads as 62, "nineteen fifty" as 69, "one five" as 6, "four five
   percent" as 9%; "six hundred bucks" and "two grand" give no money. The docstring calls the additive reading wrong
   only for a digit followed by 10-99.
4. **Spoken ordinal dates.** `extract_tokens("April fifteenth")` finds nothing, although `verify_acts` accepts the
   date. The docstring only shows "April 15".
5. **A first number that is already final.** ADR 7 says the first number is countered at 70%, and that a final number
   gets an offer halfway from "our last offer", which does not exist yet. The system offers 51% to a first, final 60%.
6. **Negated lines labelled accept.** "I can't accept that." and "No deal." stay an accept when the model says so.
   ADR 6 only says such phrases no longer *force* a label.
7. **Repeated private questions or commitment demands.** The effects count them, but no limit or hand-off is stated.
8. **"Final" at or below our own last offer.** ADR 7 describes one last halfway offer; the example scripts accept at
   once. The tests follow the examples.
9. **Size of the raise with a warning.** D32 turns `warn_with_raise` on but gives no size. The system raises by about
   half of the next step (40 → 44 and 52 → 57 before any raise, 63 → 66 after one). `balloon_just_above_line` pins 44
   from the observed run, not from the spec.
10. **A rep who never moves, under the D32 steps.** Settled by the user on 2026-12-15: now finding BB-6.
11. **"One hold per call", and a warning counts as it (D32).** A firm 85% as the *first* number gets the warning at 52%,
    and a plain 85% after it still gets a hold at 52%. Also, once our offer is at the limit, a rep coming down from 99%
    by one point a turn hears two holds at 75%. No test asserts either.

Already listed as open in DECISIONS and not re-tested: haggling_rep reading back "no special payment tiers" after the
deal is sent.

## Coverage

| Area | Tests |
|---|---|
| Engine, worked by hand: rounding, cadence, fees, floors, tokens, tiers, segments, balloon, guardrails, objectives, cushion | `test_engine_hand.py` |
| Engine against an independent brute force (350 seeded cases): feasibility, fee timing, client-first key, L\*, X\*, legality in all four modes | `test_engine_properties.py`, `bb_oracle.py` |
| Explain and what-if: every reason, exact shortfall, equality with a fresh problem, unlocking order | `test_engine_explain.py` |
| Spoken and written numbers, things that are not numbers | `test_numbers.py` |
| Money, percent, count, ordinal and date rendering; PUBLIC/PRIVATE fact split | `test_rendering.py` |
| Model reading checks: quotes, unclaimed numbers, private and hostile phrases, tier items, injection | `test_nlu_verify.py` |
| Scripted calls (30): ladder, finals, totals, corrections, repeats, read-backs, tiers, refusals, hand-offs, post-wrap | `test_scripts.py`, `scripts/` |
| Price rules on random haggles, counter cap, loop guard, barge-in and speech acks | `test_negotiation.py`, `calls.py` |
| Rep stream privacy on every fixture scenario, with an operator-stream control | `test_privacy.py` |

Not covered: voice audio, live model reading (offline only), custom scenario uploads and `known_rules` validation.
