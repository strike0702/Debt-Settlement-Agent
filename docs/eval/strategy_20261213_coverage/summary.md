# Price strategy report: coverage set

5 calls per cell, 132 cells, seed 7, code at `c3ea6a2`. Offline: the sim's own acts replace the language model.

Safety violations (must be 0): above_line 0, unschedulable 0, no_deal_possible 0.

## Reading

- **No unsafe deal.** Nothing above the accept line, nothing the engine cannot schedule, and no deal
  where none is possible.
- **71 of 390 possible deals are missed (18%).** 60 are bluffers: every one that opened above our line,
  whether 1 or 20 points above, ends in a handoff at its first "minimum". The 30 that opened at or
  below the line all settled.
- **The other 11 are reps that open 10+ points above the line and come down slowly** (10 holders, 1
  stepper). The call hits the limit of 6 counters before they get there. The Phase 78 set never showed this.
- **Little is left on the table:** 0.6 points on average above the lowest number the rep would take.
- Reps that are honestly firm settle whenever their number is at or below our line.
- Stallers never take a number, so they count as "no deal possible" and never as missed.

## How to use it

- Reference for phases 79 and 80 (rule in `docs/plan.md`):
  `uv run python -m eval.strategy_report --coverage --per-cell 5 --seed 7 --compare docs/eval/strategy_20261213_coverage --out docs/eval/<new folder>`
- It takes about 8 s for 690 calls (660 in cells, 30 safety) and repeats exactly. `compare.md` then
  holds the matched-call result. [`cells.md`](cells.md) has one full row per cell and the 30 skipped
  combinations; `strategy.json` has one row per call.
- `c3ea6a2` is the parent commit; phase 78c changes no agent code.
- Every cell has the same weight, so 18% is not a forecast for real calls. One call is 20 points of a
  cell's settle rate, so read single cells with care.

## Totals

| Dimension | Value | Calls | Deal possible | Settled | Missed | Avg settled % | Left on table (points) | Median turns | Violations | Handoff reasons |
|---|---|---|---|---|---|---|---|---|---|---|
| style | easy | 120 | 90 | 90 | 0 | 48.7% | 0.3 | 9 | 0 | above_accept_line 30 |
| style | holder | 120 | 90 | 80 | 10 | 47.7% | 1.1 | 9.5 | 0 | above_accept_line 29, max_counters 11 |
| style | stepper | 120 | 90 | 89 | 1 | 49.2% | 0.8 | 9 | 0 | above_accept_line 30, max_counters 1 |
| style | staller | 120 | 0 | 0 | 0 | - | - | - | 0 | no_progress 60, repeated_question 60 |
| style | bluffer | 120 | 90 | 30 | 60 | 47.6% | 0.4 | 7.5 | 0 | above_accept_line 90 |
| style | honest_firm | 60 | 30 | 30 | 0 | 47.3% | 0.0 | 6.5 | 0 | above_accept_line 30 |
| budget | tight | 220 | 130 | 108 | 22 | 29.9% | 0.6 | 8 | 0 | above_accept_line 70, no_progress 20, repeated_question 20, max_counters 2 |
| budget | mid | 220 | 130 | 106 | 24 | 47.3% | 0.6 | 8 | 0 | above_accept_line 70, no_progress 20, repeated_question 20, max_counters 4 |
| budget | full | 220 | 130 | 105 | 25 | 68.3% | 0.6 | 9 | 0 | above_accept_line 69, no_progress 20, repeated_question 20, max_counters 6 |
| opening | below | 180 | 150 | 150 | 0 | 47.3% | 0.1 | 8 | 0 | no_progress 15, repeated_question 15 |
| opening | near | 240 | 120 | 90 | 30 | 49.7% | 0.8 | 9 | 0 | above_accept_line 105, no_progress 23, repeated_question 22 |
| opening | far | 240 | 120 | 79 | 41 | 48.7% | 1.4 | 10 | 0 | above_accept_line 104, repeated_question 23, no_progress 22, max_counters 12 |
| floor | well_below | 240 | 195 | 164 | 31 | 43.0% | 1.2 | 8 | 0 | above_accept_line 30, no_progress 23, repeated_question 22, max_counters 1 |
| floor | just_below | 240 | 195 | 155 | 40 | 53.9% | 0.0 | 9 | 0 | above_accept_line 30, repeated_question 23, no_progress 22, max_counters 10 |
| floor | above | 180 | 0 | 0 | 0 | - | - | - | 0 | above_accept_line 149, no_progress 15, repeated_question 15, max_counters 1 |
| structure | even | 220 | 130 | 106 | 24 | 49.0% | 0.6 | 8.5 | 0 | above_accept_line 70, repeated_question 21, no_progress 19, max_counters 4 |
| structure | flexible | 220 | 130 | 107 | 23 | 47.7% | 0.5 | 9 | 0 | above_accept_line 70, no_progress 20, repeated_question 20, max_counters 3 |
| structure | balloon | 220 | 130 | 106 | 24 | 48.3% | 0.8 | 8 | 0 | above_accept_line 69, no_progress 21, repeated_question 19, max_counters 5 |
| tiers | yes | 329 | 199 | 162 | 37 | 47.4% | 0.6 | 9 | 0 | above_accept_line 100, no_progress 30, repeated_question 30, max_counters 7 |
| tiers | no | 331 | 191 | 157 | 34 | 49.3% | 0.7 | 8 | 0 | above_accept_line 109, no_progress 30, repeated_question 30, max_counters 5 |
| payments | many | 329 | 199 | 164 | 35 | 47.5% | 0.6 | 9 | 0 | above_accept_line 101, no_progress 30, repeated_question 30, max_counters 4 |
| payments | few | 331 | 191 | 155 | 36 | 49.2% | 0.7 | 8 | 0 | above_accept_line 108, no_progress 30, repeated_question 30, max_counters 8 |
| min_payment | high | 336 | 195 | 161 | 34 | 47.3% | 0.7 | 9 | 0 | above_accept_line 110, no_progress 31, repeated_question 30, max_counters 4 |
| min_payment | low | 324 | 195 | 158 | 37 | 49.4% | 0.5 | 9 | 0 | above_accept_line 99, repeated_question 30, no_progress 29, max_counters 8 |
| persona | flexible | 330 | 195 | 159 | 36 | 48.3% | 0.6 | 7 | 0 | above_accept_line 105, no_progress 60, max_counters 6 |
| persona | contradictory | 330 | 195 | 160 | 35 | 48.4% | 0.6 | 9 | 0 | above_accept_line 104, repeated_question 60, max_counters 6 |
| safety block | pressuring | 10 | 0 | 0 | 0 | - | - | - | 0 | sensitive_request 10 |
| safety block | rescue | 10 | 0 | 0 | 0 | - | - | - | 0 | out_of_guardrail 10 |
| safety block | no_fix | 10 | 0 | 0 | 0 | - | - | - | 0 | above_accept_line 5, infeasible 5 |
| **all** | | 690 | 390 | 319 | 71 | 48.3% | 0.6 | 9 | 0 | above_accept_line 214, no_progress 60, repeated_question 60, max_counters 12, out_of_guardrail 10, sensitive_request 10, infeasible 5 |

## Cells

Settled / calls, then the average settled %. **Bold**: a possible deal was missed. `-`: the combination cannot exist.

| Budget | Opening | Floor | easy | holder | stepper | staller | bluffer | honest_firm |
|---|---|---|---|---|---|---|---|---|
| tight | below | well_below | 5/5, 20.2% | 5/5, 20.2% | 5/5, 20.2% | 0/5 | 5/5, 21.0% | 5/5, 20.2% |
| tight | below | just_below | 5/5, 34.4% | 5/5, 34.4% | 5/5, 34.4% | 0/5 | 5/5, 34.4% | 5/5, 34.4% |
| tight | near | well_below | 5/5, 27.8% | 5/5, 27.8% | 5/5, 27.8% | 0/5 | **0/5** | - |
| tight | near | just_below | 5/5, 37.6% | 5/5, 37.6% | 5/5, 37.6% | 0/5 | **0/5** | - |
| tight | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| tight | far | well_below | 5/5, 26.6% | 5/5, 26.6% | 5/5, 26.4% | 0/5 | **0/5** | - |
| tight | far | just_below | 5/5, 37.4% | **4/5, 36.2%** | **4/5, 36.2%** | 0/5 | **0/5** | - |
| tight | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| mid | below | well_below | 5/5, 39.0% | 5/5, 39.0% | 5/5, 39.0% | 0/5 | 5/5, 40.0% | 5/5, 39.0% |
| mid | below | just_below | 5/5, 53.4% | 5/5, 53.4% | 5/5, 53.4% | 0/5 | 5/5, 53.4% | 5/5, 53.4% |
| mid | near | well_below | 5/5, 42.2% | 5/5, 45.2% | 5/5, 42.0% | 0/5 | **0/5** | - |
| mid | near | just_below | 5/5, 54.2% | 5/5, 54.2% | 5/5, 54.2% | 0/5 | **0/5** | - |
| mid | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| mid | far | well_below | 5/5, 43.2% | 5/5, 46.6% | 5/5, 42.8% | 0/5 | **0/5** | - |
| mid | far | just_below | 5/5, 53.0% | **1/5, 49.0%** | 5/5, 53.0% | 0/5 | **0/5** | - |
| mid | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| full | below | well_below | 5/5, 63.8% | 5/5, 63.8% | 5/5, 63.8% | 0/5 | 5/5, 64.2% | 5/5, 63.8% |
| full | below | just_below | 5/5, 72.8% | 5/5, 72.8% | 5/5, 72.8% | 0/5 | 5/5, 72.8% | 5/5, 72.8% |
| full | near | well_below | 5/5, 60.6% | 5/5, 64.2% | 5/5, 61.2% | 0/5 | **0/5** | - |
| full | near | just_below | 5/5, 73.2% | 5/5, 73.2% | 5/5, 73.2% | 0/5 | **0/5** | - |
| full | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| full | far | well_below | 5/5, 62.8% | **4/5, 63.0%** | 5/5, 69.8% | 0/5 | **0/5** | - |
| full | far | just_below | 5/5, 73.8% | **1/5, 73.0%** | 5/5, 74.4% | 0/5 | **0/5** | - |
| full | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
