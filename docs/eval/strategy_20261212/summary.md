# Price strategy report

200 calls per style, seed 7, code at `ed6ef5b`. Offline: the sim's own acts replace the language model. Every call is a possible deal.

| Rep style | Calls | Settled | Avg settled % of balance | Median turns to settle | Handed off | Handoff reasons |
|---|---|---|---|---|---|---|
| easy | 200 | 200 (100.0%) | 47.1% | 7 | 0 (0.0%) | - |
| holder | 200 | 200 (100.0%) | 58.6% | 10 | 0 (0.0%) | - |
| stepper | 200 | 200 (100.0%) | 58.4% | 10 | 0 (0.0%) | - |
| staller | 200 | 0 (0.0%) | - | - | 200 (100.0%) | no_progress 100, repeated_question 100 |
| bluffer | 200 | 85 (42.5%) | 61.2% | 7 | 115 (57.5%) | above_accept_line 115 |
| **all** | 1000 | 685 (68.5%) | 55.5% | 9 | 315 (31.5%) | above_accept_line 115, no_progress 100, repeated_question 100 |

## Reading

- **Bluffers are where we lose deals.** 115 of 200 end in an `above_accept_line` handoff: every one
  that opened above our accept line. We hand off on its first "minimum", with no second try. All 85
  that opened at or below the line settled.
- Those 115 reps would have taken 58.9% on average, against an accept line of 74.1%.
- Holders and steppers always settle, on average within half a point of the lowest number they would take.
  Easy reps settle 23 points above theirs, because our first counter is already over it.
- Stallers never take a number, so 0% is the right score for them and 80% is the ceiling for "all".

## How to use it

- This is the baseline for phases 79 and 80 (rule in `docs/plan.md`). Same command, new folder:
  `uv run python -m eval.strategy_report --per-style 200 --seed 7 --out docs/eval/<new folder>`
  (about 15 s). The run is deterministic. `ed6ef5b` is the parent commit; phase 78 changes no agent code.
- **Watch the "all" average.** It also moves when more bluffers settle. If all 115 settled at 62.5%
  or more, it would rise by over 1 point with nobody else paying more. `strategy.json` has one row
  per call, so compare the calls settled in both runs as well.
- The 57.5% handoff rate depends on the set: bluffers open 10 to 25 points above their floor, the
  other styles almost never open above the line, and 179 of the 200 clients can afford 100%.
  Use it to compare versions, not as a forecast for real calls.
