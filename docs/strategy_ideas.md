# Negotiation strategy: brainstorm of options

## Context

The user wants to discuss how to improve the negotiation strategy before the next phase. Prompted by
a live call where "minimum seventy five" made the agent hand off at once (`ladder.py:229`).
This file lists the options for discussion. Nothing is built yet. Once approved, it gets saved to
`docs/strategy_ideas.md` in the repo, and the ones the user picks become phase prompts.

**Today's strategy** (`app/agent/policy/ladder.py`, config in `app/config.py:138`):
- Accept line = 75% of the client's max.
- Open at 0.7 × min(ask, line). The rep's first number is never accepted.
- Rep moves → we concede half their move. Rep holds → hold once, then two steps to the line.
- Rep firm above the line → hand off now. Max 6 counters, max 24 turns.
- Ask above the client max → one term trade (first date → min payment → max payments) before the price talk.

---

## A. Before handing off (fewer lost deals)

1. **Veiled warning before the handoff.** The first firm ask above the line gets something like "That's
   well beyond what I can agree to on this call. We're at 47%. Any room?" A second firm ask hands off.
   *Example:* the call above would have got one more chance at 75 → maybe 70.
   *Cost:* small. *Risk:* one extra turn on calls that were truly dead.
2. **Use the gap between the line and the client max.** Today we stop at 75% of the max, but the client
   could pay up to 100%. Option: the warning turn may offer one "stretch" counter above the line (still
   ≤ max, never spoken as a limit). *Trade-off:* better close rate, but the client pays more. This is a
   business call.
3. **Trade terms instead of price when stuck.** Today a term trade only happens when the ask is above
   the client *max*. Extend it to "firm above the line": "If we could start payments sooner / pay in
   fewer instalments, could you do 65%?" The engine already scores each schedule.
   *Example:* "two payments instead of six" is often worth points to a creditor.
4. **Callback instead of a cold handoff.** Offer: "Let me take 75% back to the client and call you
   tomorrow". This is softer than "a specialist will review it". The reason code stays the same.

## B. How we move (concession shape)

5. **Shrinking steps.** Each concession is smaller than the last (for example 50% → 30% → 15% of the
   gap), so the rep reads that we're near our limit. Today the steps are equal halves.
6. **Reciprocity tied to their move size.** Already half their move. Add a floor (a tiny move gets a
   hold, not a token step) and a cap (a big drop doesn't make us jump past the midpoint).
7. **Anchor tuned to the creditor's opening.** A 0.7 ratio against a rep who opens at 78 gives 47%. That
   can sound insulting and trigger "minimum 75" sooner. Option: anchor nearer the midpoint when the
   rep's first ask is already close to the line.
8. **Round, human-sounding numbers.** Counter at 50% or 55% rather than 47% or 53% when the engine
   allows it (stay on the feasible grid). Odd numbers sound robotic. Precise ones signal room.

## C. What we say (justification, no private data)

9. **Give a reason with each counter.** Use PUBLIC hardship framing: "The client is on a fixed program
   budget" or "This is a lump-sum-style plan, which reduces your collection cost." NLG gets a reason
   code, never a figure.
10. **Highlight value to the creditor.** Use facts like "first payment within 2 weeks" or "only 3
    payments" when those terms are good for the creditor, to justify a lower percent.
11. **Label the final offer.** When the ladder reaches the line, say it once: "This is the best I can
    do today." Today the last step sounds like any other.

## D. Reading the rep

12. **Treat "minimum" / "firm" as soft on the first say.** Many reps say "minimum" as a tactic. Only a
    repeat (or "final" / "can't go lower" twice) counts as truly firm. This overlaps with #1.
13. **Spot creditor rules that hint at a price.** Some reps reveal the policy ("we can settle at 60 if
    paid in 3"). Capture conditional offers ("X if Y") as a new act and evaluate Y in the engine.
    *Cost:* large (new NLU act, plus scripted calls).
14. **Pace.** Don't counter in the same breath as a rule question. Short turns make room for the rep to
    make the next move.

## E. Measuring it (needed for any of the above)

15. **Strategy eval on the simulator.** Run N sim calls per rep persona (hard-line, soft, bluffer).
    Track settle rate, average settled % of balance, turns to settle and handoff rate. Compare the
    current ladder vs each change. `sim/` already plays reps; this adds personas and a report.
    Without it we only have anecdotes from single calls.

---

## Recommendation (for discussion)

- **Do first, cheap:** #1 + #12 (warn once, firm counts on the repeat), #11 (label the final offer),
  #8 (round numbers).
- **Next:** #15 (sim strategy eval), so #3, #5 and #7 are judged on numbers, not feel.
- **Business decision for you:** #2 (whether we ever go above the 75% line).
- **Later / larger:** #13 (conditional offers), #9 and #10 (reasons in NLG).

Rules that hold for all of them: the code decides every number; no private value is ever spoken; the
engine checks feasibility; oracle and golden tests are updated for each behaviour change.

## Next step after approval

Save this file to `docs/strategy_ideas.md`. You pick the options. I write the phase 78 plan in
`docs/plan.md` (this pick plus the 65 → 59% bug, BB-5, BB-4 and BB-1) and wait for your "go".
