# Phase 79: three quick price fixes, measured

**Result.** The warning before a handoff passes the adoption rule and saves 48 of the 60 bluffing reps we
used to lose. All three changes together **fail** it, because of the rounding. Every flag is off by
default; the user decides (DECISIONS D31).

| Flag | What it does |
|---|---|
| `warn_before_handoff` | First firm number above our line: one warning plus our offer. The next one hands off. |
| `label_final_offer` | The raise that reaches the top of our range says "This is the best I can do today." |
| `round_counters` | Says a multiple of 5% when a legal one is at most 2 points below the computed counter. |

Coverage set, 690 calls, seed 7, against [the Phase 78c baseline](../strategy_20261213_coverage/summary.md).
Offline and repeatable. With the three flags off, all 690 calls are identical to the baseline.

## Settled, of the deals that were possible

| Rep style | Possible | Before | All three | Warning only | Label only | Rounding only |
|---|---|---|---|---|---|---|
| easy | 90 | 90 | 90 | 90 | 90 | 90 |
| holder | 90 | 80 | 80 | 80 | 80 | 80 |
| stepper | 90 | 89 | 89 | 89 | 89 | 89 |
| bluffer | 90 | 30 | **76** | **78** | 30 | 30 |
| honest_firm | 30 | 30 | 30 | 30 | 30 | 30 |
| **all** | 390 | 319 | 365 | 367 | 319 | 319 |

Stallers never take a number, so no deal with one is possible.

## Adoption rule (`docs/plan.md`)

| Criterion | All three | Warning only | Label only | Rounding only |
|---|---|---|---|---|
| Settle rate at least the baseline, every style | pass | pass | pass | pass |
| Bluffer strictly higher | pass (30 → 76) | pass (30 → 78) | **fail** (30 → 30) | **fail** (30 → 30) |
| Calls settled in both runs (319): average at most +1 point | pass (0.00) | pass (0.00) | pass (0.00) | pass (0.00) |
| Same, at most +2 points in every cell | **fail** (+3.25 in one) | pass (no change) | pass (no change) | **fail** (+3.25 in one) |
| Safety violations 0 | pass | pass | pass | pass |
| No new handoff reasons | pass | pass | pass | pass |
| Main oracle eval thresholds | PASS | PASS | PASS | PASS |
| **Verdict** | **fail** | **pass** | **fail** | **fail** |

## Reading

- **Warning.** The 48 saved deals close 2.0 points above the lowest number the rep would take, on
  average, and 6.9 points below our line. No call that settled before pays more. The cost: the 154 calls
  that still end in an `above_accept_line` handoff run about one turn longer (1.1 on average).
- **The 12 bluffers still lost** all opened 10+ points above the line with a floor just under it. They now
  reach the limit of 6 counters (`max_counters`), like the holders in the baseline.
- **Label.** It changes words, not numbers, and the offline rep does not react to words. So it cannot
  raise the bluffer rate, and this eval cannot say whether it helps. It did no harm: warning and label
  together give the same 690 calls as the warning alone (an extra run, not one of the four planned).
- **Rounding.** It does not pay for itself. The average does not move (42 calls change price: 29 lower,
  13 higher), but in `full/far/well_below/holder` the four matched calls pay 3.25 points more. A lower
  first offer shifts the later steps, so one of those calls closes at 68% instead of 63%. It also loses
  two bluffers the warning saves, both to `max_counters`. The cell holds 4 matched calls, so the size is
  uncertain, but the rule was written before the run and is applied as it is.

## Files and how to repeat

Nothing was changed after seeing a result. A folder per run: `compare.md` (matched calls) and `tables.md`
(totals and cells). `all/` and `warn/` also keep `strategy.json`, one row per call. `be6758b` in the tables
is the parent commit; the code is this phase's.

```
WARN_BEFORE_HANDOFF=true LABEL_FINAL_OFFER=true ROUND_COUNTERS=true \
uv run python -m eval.strategy_report --coverage --per-cell 5 --seed 7 \
  --compare docs/eval/strategy_20261213_coverage --out docs/eval/<new folder>
```

Set only the flags you want. `bluffer` is a simulated tactic, and every cell weighs the same, so 48 saved
deals is not a forecast for real calls.
