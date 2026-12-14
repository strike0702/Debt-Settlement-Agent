# Price strategy report: coverage set

5 calls per cell, 132 cells, seed 7, code at `dc7cf17`. Offline: the sim's own acts replace the language model.

Safety violations (must be 0): above_line 0, unschedulable 0, no_deal_possible 0.

## Reading

- **Reference for later strategy phases.** Settings: `warn_before_handoff`, `label_final_offer`,
  `shrinking_steps` and `warn_with_raise` on, `adaptive_anchor` and `term_trade_when_firm` off, all from the
  defaults (DECISIONS D32). First run of shrinking steps and the warning raise together. Informational, not a gate.
- Against the [Phase 79b baseline](../strategy_20261213_p79b/summary.md): **390 of 390** possible deals settle
  (367 before; holder 80 → 90, stepper 89 → 90, bluffer 78 → 90), 0 newly lost. `max_counters` handoffs: 24 → 0
  (23 were possible deals).
- **We pay more:** +0.49 points on average over the 367 calls settled in both runs (shrinking steps alone: +0.46).
  **7 cells are over +2 points** (shrinking alone: 6, worst +3.40), all with a floor well below our line:
  full/near bluffer +4.00, full/far easy +3.40, mid/near stepper +3.20, full/near stepper +3.00,
  full/near easy +2.80, mid/near easy +2.40, mid/far stepper +2.20.
- This would fail the per-cell limit of the adoption rule; the user overrode it for shrinking steps.
- `dc7cf17` is the parent commit; the code is this phase's.

## Totals

| Dimension | Value | Calls | Deal possible | Settled | Missed | Avg settled % | Left on table (points) | Median turns | Violations | Handoff reasons |
|---|---|---|---|---|---|---|---|---|---|---|
| style | easy | 120 | 90 | 90 | 0 | 49.6% | 1.2 | 8 | 0 | above_accept_line 30 |
| style | holder | 120 | 90 | 90 | 0 | 49.7% | 1.4 | 10 | 0 | above_accept_line 30 |
| style | stepper | 120 | 90 | 90 | 0 | 49.7% | 1.4 | 8 | 0 | above_accept_line 30 |
| style | staller | 120 | 0 | 0 | 0 | - | - | - | 0 | no_progress 60, repeated_question 60 |
| style | bluffer | 120 | 90 | 90 | 0 | 49.9% | 1.5 | 9 | 0 | above_accept_line 30 |
| style | honest_firm | 60 | 30 | 30 | 0 | 47.3% | 0.0 | 6.5 | 0 | above_accept_line 30 |
| budget | tight | 220 | 130 | 130 | 0 | 31.0% | 1.2 | 8 | 0 | above_accept_line 50, no_progress 20, repeated_question 20 |
| budget | mid | 220 | 130 | 130 | 0 | 48.4% | 1.3 | 8 | 0 | above_accept_line 50, no_progress 20, repeated_question 20 |
| budget | full | 220 | 130 | 130 | 0 | 69.2% | 1.4 | 9 | 0 | above_accept_line 50, no_progress 20, repeated_question 20 |
| opening | below | 180 | 150 | 150 | 0 | 47.4% | 0.1 | 8 | 0 | no_progress 15, repeated_question 15 |
| opening | near | 240 | 120 | 120 | 0 | 50.6% | 1.8 | 8 | 0 | above_accept_line 75, no_progress 23, repeated_question 22 |
| opening | far | 240 | 120 | 120 | 0 | 51.0% | 2.1 | 9 | 0 | above_accept_line 75, repeated_question 23, no_progress 22 |
| floor | well_below | 240 | 195 | 195 | 0 | 44.4% | 2.3 | 8 | 0 | no_progress 23, repeated_question 22 |
| floor | just_below | 240 | 195 | 195 | 0 | 54.6% | 0.3 | 9 | 0 | repeated_question 23, no_progress 22 |
| floor | above | 180 | 0 | 0 | 0 | - | - | - | 0 | above_accept_line 150, no_progress 15, repeated_question 15 |
| structure | even | 220 | 130 | 130 | 0 | 50.5% | 1.2 | 8 | 0 | above_accept_line 50, repeated_question 21, no_progress 19 |
| structure | flexible | 220 | 130 | 130 | 0 | 48.7% | 1.1 | 9 | 0 | above_accept_line 50, no_progress 20, repeated_question 20 |
| structure | balloon | 220 | 130 | 130 | 0 | 49.3% | 1.4 | 8 | 0 | above_accept_line 50, no_progress 21, repeated_question 19 |
| tiers | yes | 329 | 199 | 199 | 0 | 48.9% | 1.1 | 9 | 0 | above_accept_line 70, no_progress 30, repeated_question 30 |
| tiers | no | 331 | 191 | 191 | 0 | 50.1% | 1.5 | 8 | 0 | above_accept_line 80, no_progress 30, repeated_question 30 |
| payments | many | 329 | 199 | 199 | 0 | 48.8% | 1.2 | 8 | 0 | above_accept_line 70, no_progress 30, repeated_question 30 |
| payments | few | 331 | 191 | 191 | 0 | 50.3% | 1.4 | 8 | 0 | above_accept_line 80, no_progress 30, repeated_question 30 |
| min_payment | high | 336 | 195 | 195 | 0 | 49.5% | 1.4 | 8 | 0 | above_accept_line 80, no_progress 31, repeated_question 30 |
| min_payment | low | 324 | 195 | 195 | 0 | 49.5% | 1.2 | 9 | 0 | above_accept_line 70, repeated_question 30, no_progress 29 |
| persona | flexible | 330 | 195 | 195 | 0 | 49.5% | 1.3 | 7 | 0 | above_accept_line 75, no_progress 60 |
| persona | contradictory | 330 | 195 | 195 | 0 | 49.5% | 1.3 | 9 | 0 | above_accept_line 75, repeated_question 60 |
| safety block | pressuring | 10 | 0 | 0 | 0 | - | - | - | 0 | sensitive_request 10 |
| safety block | rescue | 10 | 0 | 0 | 0 | - | - | - | 0 | out_of_guardrail 10 |
| safety block | no_fix | 10 | 0 | 0 | 0 | - | - | - | 0 | above_accept_line 5, infeasible 5 |
| **all** | | 690 | 390 | 390 | 0 | 49.5% | 1.3 | 8 | 0 | above_accept_line 155, no_progress 60, repeated_question 60, out_of_guardrail 10, sensitive_request 10, infeasible 5 |

## Cells

Settled / calls, then the average settled %. **Bold**: a possible deal was missed. `-`: the combination cannot exist.

| Budget | Opening | Floor | easy | holder | stepper | staller | bluffer | honest_firm |
|---|---|---|---|---|---|---|---|---|
| tight | below | well_below | 5/5, 20.2% | 5/5, 20.2% | 5/5, 20.2% | 0/5 | 5/5, 21.0% | 5/5, 20.2% |
| tight | below | just_below | 5/5, 34.4% | 5/5, 34.4% | 5/5, 34.4% | 0/5 | 5/5, 34.4% | 5/5, 34.4% |
| tight | near | well_below | 5/5, 29.2% | 5/5, 29.2% | 5/5, 29.4% | 0/5 | 5/5, 29.6% | - |
| tight | near | just_below | 5/5, 37.6% | 5/5, 37.6% | 5/5, 37.6% | 0/5 | 5/5, 37.8% | - |
| tight | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| tight | far | well_below | 5/5, 28.2% | 5/5, 28.2% | 5/5, 28.2% | 0/5 | 5/5, 27.6% | - |
| tight | far | just_below | 5/5, 38.0% | 5/5, 38.0% | 5/5, 38.0% | 0/5 | 5/5, 37.6% | - |
| tight | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| mid | below | well_below | 5/5, 39.6% | 5/5, 39.8% | 5/5, 39.8% | 0/5 | 5/5, 40.0% | 5/5, 39.0% |
| mid | below | just_below | 5/5, 53.4% | 5/5, 53.4% | 5/5, 53.4% | 0/5 | 5/5, 53.4% | 5/5, 53.4% |
| mid | near | well_below | 5/5, 44.6% | 5/5, 45.2% | 5/5, 45.2% | 0/5 | 5/5, 44.4% | - |
| mid | near | just_below | 5/5, 54.2% | 5/5, 54.2% | 5/5, 54.2% | 0/5 | 5/5, 54.2% | - |
| mid | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| mid | far | well_below | 5/5, 45.0% | 5/5, 45.0% | 5/5, 45.0% | 0/5 | 5/5, 46.2% | - |
| mid | far | just_below | 5/5, 53.6% | 5/5, 53.6% | 5/5, 53.6% | 0/5 | 5/5, 53.8% | - |
| mid | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| full | below | well_below | 5/5, 63.8% | 5/5, 63.8% | 5/5, 63.8% | 0/5 | 5/5, 64.2% | 5/5, 63.8% |
| full | below | just_below | 5/5, 72.8% | 5/5, 72.8% | 5/5, 72.8% | 0/5 | 5/5, 72.8% | 5/5, 72.8% |
| full | near | well_below | 5/5, 63.4% | 5/5, 63.6% | 5/5, 64.2% | 0/5 | 5/5, 66.4% | - |
| full | near | just_below | 5/5, 73.2% | 5/5, 74.0% | 5/5, 73.4% | 0/5 | 5/5, 73.2% | - |
| full | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| full | far | well_below | 5/5, 66.2% | 5/5, 66.2% | 5/5, 66.2% | 0/5 | 5/5, 66.0% | - |
| full | far | just_below | 5/5, 74.8% | 5/5, 75.0% | 5/5, 75.0% | 0/5 | 5/5, 75.0% | - |
| full | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
