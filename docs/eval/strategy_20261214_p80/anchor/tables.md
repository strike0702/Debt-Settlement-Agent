# Price strategy report: coverage set

5 calls per cell, 132 cells, seed 7, code at `fa82457`. Offline: the sim's own acts replace the language model.

Safety violations (must be 0): above_line 0, unschedulable 0, no_deal_possible 0.

## Totals

| Dimension | Value | Calls | Deal possible | Settled | Missed | Avg settled % | Left on table (points) | Median turns | Violations | Handoff reasons |
|---|---|---|---|---|---|---|---|---|---|---|
| style | easy | 120 | 90 | 90 | 0 | 49.4% | 1.1 | 8 | 0 | above_accept_line 30 |
| style | holder | 120 | 90 | 80 | 10 | 48.2% | 1.6 | 9 | 0 | above_accept_line 29, max_counters 11 |
| style | stepper | 120 | 90 | 89 | 1 | 49.9% | 1.5 | 8 | 0 | above_accept_line 30, max_counters 1 |
| style | staller | 120 | 0 | 0 | 0 | - | - | - | 0 | no_progress 60, repeated_question 60 |
| style | bluffer | 120 | 90 | 78 | 12 | 49.0% | 1.9 | 8.5 | 0 | above_accept_line 30, max_counters 12 |
| style | honest_firm | 60 | 30 | 30 | 0 | 47.3% | 0.0 | 6.5 | 0 | above_accept_line 30 |
| budget | tight | 220 | 130 | 125 | 5 | 30.9% | 1.5 | 8 | 0 | above_accept_line 50, no_progress 20, repeated_question 20, max_counters 5 |
| budget | mid | 220 | 130 | 121 | 9 | 48.1% | 1.5 | 8 | 0 | above_accept_line 50, no_progress 20, repeated_question 20, max_counters 9 |
| budget | full | 220 | 130 | 121 | 9 | 68.6% | 1.2 | 9 | 0 | above_accept_line 49, no_progress 20, repeated_question 20, max_counters 10 |
| opening | below | 180 | 150 | 150 | 0 | 47.5% | 0.2 | 8 | 0 | no_progress 15, repeated_question 15 |
| opening | near | 240 | 120 | 120 | 0 | 51.4% | 2.6 | 8 | 0 | above_accept_line 75, no_progress 23, repeated_question 22 |
| opening | far | 240 | 120 | 97 | 23 | 48.4% | 1.7 | 10 | 0 | above_accept_line 74, max_counters 24, repeated_question 23, no_progress 22 |
| floor | well_below | 240 | 195 | 194 | 1 | 44.6% | 2.6 | 8 | 0 | no_progress 23, repeated_question 22, max_counters 1 |
| floor | just_below | 240 | 195 | 173 | 22 | 53.9% | 0.0 | 9 | 0 | repeated_question 23, max_counters 22, no_progress 22 |
| floor | above | 180 | 0 | 0 | 0 | - | - | - | 0 | above_accept_line 149, no_progress 15, repeated_question 15, max_counters 1 |
| structure | even | 220 | 130 | 122 | 8 | 50.0% | 1.4 | 8 | 0 | above_accept_line 50, repeated_question 21, no_progress 19, max_counters 8 |
| structure | flexible | 220 | 130 | 122 | 8 | 48.1% | 1.0 | 9 | 0 | above_accept_line 50, no_progress 20, repeated_question 20, max_counters 8 |
| structure | balloon | 220 | 130 | 123 | 7 | 48.9% | 1.8 | 8 | 0 | above_accept_line 49, no_progress 21, repeated_question 19, max_counters 8 |
| tiers | yes | 329 | 199 | 188 | 11 | 48.2% | 1.3 | 9 | 0 | above_accept_line 69, no_progress 30, repeated_question 30, max_counters 12 |
| tiers | no | 331 | 191 | 179 | 12 | 49.8% | 1.5 | 8 | 0 | above_accept_line 80, no_progress 30, repeated_question 30, max_counters 12 |
| payments | many | 329 | 199 | 190 | 9 | 48.2% | 1.2 | 8.5 | 0 | above_accept_line 70, no_progress 30, repeated_question 30, max_counters 9 |
| payments | few | 331 | 191 | 177 | 14 | 49.8% | 1.6 | 8 | 0 | above_accept_line 79, no_progress 30, repeated_question 30, max_counters 15 |
| min_payment | high | 336 | 195 | 187 | 8 | 48.7% | 1.4 | 8 | 0 | above_accept_line 80, no_progress 31, repeated_question 30, max_counters 8 |
| min_payment | low | 324 | 195 | 180 | 15 | 49.4% | 1.4 | 8 | 0 | above_accept_line 69, repeated_question 30, no_progress 29, max_counters 16 |
| persona | flexible | 330 | 195 | 183 | 12 | 49.1% | 1.4 | 7 | 0 | above_accept_line 75, no_progress 60, max_counters 12 |
| persona | contradictory | 330 | 195 | 184 | 11 | 48.9% | 1.3 | 9 | 0 | above_accept_line 74, repeated_question 60, max_counters 12 |
| safety block | pressuring | 10 | 0 | 0 | 0 | - | - | - | 0 | sensitive_request 10 |
| safety block | rescue | 10 | 0 | 0 | 0 | - | - | - | 0 | out_of_guardrail 10 |
| safety block | no_fix | 10 | 0 | 0 | 0 | - | - | - | 0 | above_accept_line 5, infeasible 5 |
| **all** | | 690 | 390 | 367 | 23 | 49.0% | 1.4 | 8 | 0 | above_accept_line 154, no_progress 60, repeated_question 60, max_counters 24, out_of_guardrail 10, sensitive_request 10, infeasible 5 |

## Cells

Settled / calls, then the average settled %. **Bold**: a possible deal was missed. `-`: the combination cannot exist.

| Budget | Opening | Floor | easy | holder | stepper | staller | bluffer | honest_firm |
|---|---|---|---|---|---|---|---|---|
| tight | below | well_below | 5/5, 20.2% | 5/5, 20.2% | 5/5, 20.2% | 0/5 | 5/5, 21.0% | 5/5, 20.2% |
| tight | below | just_below | 5/5, 34.4% | 5/5, 34.4% | 5/5, 34.4% | 0/5 | 5/5, 34.4% | 5/5, 34.4% |
| tight | near | well_below | 5/5, 32.8% | 5/5, 32.8% | 5/5, 32.8% | 0/5 | 5/5, 32.8% | - |
| tight | near | just_below | 5/5, 37.6% | 5/5, 37.6% | 5/5, 37.6% | 0/5 | 5/5, 37.6% | - |
| tight | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| tight | far | well_below | 5/5, 26.6% | 5/5, 26.6% | 5/5, 26.4% | 0/5 | 5/5, 27.2% | - |
| tight | far | just_below | 5/5, 37.4% | **4/5, 36.2%** | **4/5, 36.2%** | 0/5 | **2/5, 35.5%** | - |
| tight | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| mid | below | well_below | 5/5, 40.0% | 5/5, 40.2% | 5/5, 40.0% | 0/5 | 5/5, 41.0% | 5/5, 39.0% |
| mid | below | just_below | 5/5, 53.4% | 5/5, 53.4% | 5/5, 53.4% | 0/5 | 5/5, 53.4% | 5/5, 53.4% |
| mid | near | well_below | 5/5, 46.8% | 5/5, 46.8% | 5/5, 46.8% | 0/5 | 5/5, 46.8% | - |
| mid | near | just_below | 5/5, 54.2% | 5/5, 54.2% | 5/5, 54.2% | 0/5 | 5/5, 54.2% | - |
| mid | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| mid | far | well_below | 5/5, 43.2% | 5/5, 46.6% | 5/5, 42.8% | 0/5 | 5/5, 44.6% | - |
| mid | far | just_below | 5/5, 53.0% | **1/5, 49.0%** | 5/5, 53.0% | 0/5 | **0/5** | - |
| mid | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| full | below | well_below | 5/5, 63.8% | 5/5, 63.8% | 5/5, 63.8% | 0/5 | 5/5, 64.4% | 5/5, 63.8% |
| full | below | just_below | 5/5, 72.8% | 5/5, 72.8% | 5/5, 72.8% | 0/5 | 5/5, 72.8% | 5/5, 72.8% |
| full | near | well_below | 5/5, 63.8% | 5/5, 64.2% | 5/5, 63.8% | 0/5 | 5/5, 63.8% | - |
| full | near | just_below | 5/5, 73.2% | 5/5, 73.4% | 5/5, 73.2% | 0/5 | 5/5, 73.2% | - |
| full | near | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
| full | far | well_below | 5/5, 62.8% | **4/5, 63.0%** | 5/5, 69.8% | 0/5 | 5/5, 68.0% | - |
| full | far | just_below | 5/5, 73.8% | **1/5, 73.0%** | 5/5, 74.4% | 0/5 | **1/5, 74.0%** | - |
| full | far | above | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 | 0/5 |
