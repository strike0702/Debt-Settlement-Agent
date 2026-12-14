# Phase 80: concession shape, warning raise and term trade, measured

**Result.** Two of the four changes pass the adoption rule: the warning that raises our offer (saves 1 deal)
and the term trade (changes nothing offline). Shrinking steps save **all 23** deals we still lose, but **fail**:
in 6 cells we pay more than 2 points extra. The adaptive anchor fails and saves nothing. Every flag is off by
default; the user decides (DECISIONS D32).

| Flag | What it does |
|---|---|
| `shrinking_steps` | Raises cover 1/2, then 1/3, then 1/6 of the gap to the lower of their ask and our line. One hold per call. |
| `adaptive_anchor` | A first ask within 5 points of our line is countered at 0.85 of the lower number, not 0.7. |
| `warn_with_raise` | The warning also raises our standing offer by a quarter of its gap to the line. |
| `term_trade_when_firm` | Firm again after the warning: fewer payments or a sooner start, once, for a price at or below the line. |

Coverage set, 690 calls, seed 7, against [the Phase 79b baseline](../strategy_20261213_p79b/summary.md). With
the flags off, all 690 calls are identical to it. "Combination" is the two flags that pass alone.

## Settled, of the deals that were possible

| Rep style | Possible | Before | Shrinking | Anchor | Warning raise | Term trade | Shrinking + rounding | Combination |
|---|---|---|---|---|---|---|---|---|
| easy | 90 | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| holder | 90 | 80 | **90** | 80 | 80 | 80 | **90** | 80 |
| stepper | 90 | 89 | **90** | 89 | 89 | 89 | **90** | 89 |
| bluffer | 90 | 78 | **90** | 78 | **79** | 78 | **90** | **79** |
| honest_firm | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| **all** | 390 | 367 | 390 | 367 | 368 | 367 | 390 | 368 |
| Lost to `max_counters` | | 23 | **0** | 23 | 22 | 23 | **0** | 22 |

## Adoption rule (`docs/plan.md`)

| Criterion | Shrinking | Anchor | Warning raise | Term trade | Shrinking + rounding | Combination |
|---|---|---|---|---|---|---|
| Settle rate at least the baseline, every style | pass | pass | pass | pass | pass | pass |
| Calls settled in both runs (367): average at most +1 point | pass (+0.46) | pass (+0.60) | pass (-0.01) | pass (0.00) | pass (+0.34) | pass (-0.01) |
| Same, at most +2 points in every cell | **fail** (6 cells, worst +3.40) | **fail** (9 cells, worst +5.00) | pass (worst +0.60) | pass (no change) | **fail** (4 cells, worst +5.20) | pass (worst +0.60) |
| Safety violations 0 | pass | pass | pass | pass | pass | pass |
| No new handoff reasons | pass | pass | pass | pass | pass | pass |
| Main oracle eval thresholds | PASS | PASS | PASS | PASS | PASS | PASS |
| **Verdict** | **fail** | **fail** | **pass** | **pass** | **fail** | **pass** |

## Reading

- **Shrinking steps.** The third raise reaches our line, so nobody is cut off by the 6-counter limit. The
  price: reps who come down by themselves now get a share of the whole gap instead of half their own move.
  84 of the 367 matched calls pay more, 15 pay less. All 6 failing cells are easy or stepper reps with a
  floor well below our line.
- **Adaptive anchor.** It starts higher against reps who would have come down anyway. It saves no deal.
- **Warning raise.** 185 of the 212 warnings carry a raise; the rest have no standing offer to raise or no
  room. It saves one bluffer. Of the matched calls, 17 pay more and 8 pay less.
- **Term trade.** Offered in 126 calls, taken in none, and it makes the calls that still end in an
  `above_accept_line` handoff 0.8 turns longer. This eval **cannot** show a benefit: a simulated rep that is
  still firm above the line after the warning has its real floor up there, and a better term does not lower
  that floor. So "pass" here only means "does no harm".
- **Rounding** still fails with the new step sizes.

## Choices made before the runs

- **Step sizes.** The prompt says shares of the *remaining* gap, `plan.md` says of *the gap*. The shares are
  of the whole gap (they add up to 1), so the third raise reaches the target. The other reading was run once
  afterwards, for information: 368 of 390 settled, one deal newly lost, and it fails too (5 cells, worst
  +3.20).
- **Holds with shrinking steps.** We hold once per call, the first time the rep does not move; a warning
  counts as that hold. After that every reply gets a raise until no legal number is left.
- **Opening warning.** With no standing offer there is nothing to raise, so it stays as it was.
- **Term trade choice.** The engine tries every lower payment count and every earlier month end. The highest
  price at or below the line wins, then the fewest payments. It never goes below our standing offer.
- **Simulated rep.** It could already answer a term change, but ignored a price. It now takes a trade only if
  its hidden rules allow the term and the price is at or above its floor.

Nothing was tuned after seeing a result.

## Files and how to repeat

A folder per run: `compare.md` (matched calls) and `tables.md` (totals and cells). `shrink/` and `combo/` also
keep `strategy.json`, one row per call. `fa82457` in the tables is the parent commit; the code is this phase's.

```
WARN_WITH_RAISE=true TERM_TRADE_WHEN_FIRM=true \
uv run python -m eval.strategy_report --coverage --per-cell 5 --seed 7 \
  --compare docs/eval/strategy_20261213_p79b --out docs/eval/<new folder>
```

The reps are simulated, do not react to wording, and every cell weighs the same: this is not a forecast for
real calls.
