# Phase 80b: keep the early turn when the words match

**Result: the fix works where it applies, but it does not show in the whole-call median.** When Flux took
an early end of turn back and then committed the same words, the reply used to wait for a second Haiku
read. Now it is usually ready when Flux commits. That case is a few turns per call, and Haiku's own spread
(0.8 to 2.4 s per read) hides it in the medians. The Jev first stage moves the median much more.

Three arms, one run each on 2026-12-15: `numbers_easy`, `numbers_haggle` and the new `resume` call twice.
Product UI, recorded rep audio, Claude Haiku as the NLU model.

## The case this phase fixes

Turns that Flux resumed and then committed with the same words:

| | Reply ready after Flux's end of turn |
|---|---|
| Main (2 turns, early read thrown away) | 821, 1280 ms |
| This branch (3 turns, early read kept) | 4, 4, 850 ms |
| This branch with Jev (5 turns, 4 kept) | 6, 7, 203, 260*, 679 ms |

The 850 ms turn kept its early read, but Haiku was still running when Flux committed. *Not a kept early
turn: the agent was talking at the early mark, so none was started.

The wait for Flux itself does not change: its commit came 0.3 to 1.6 s after the first early mark.

## Whole calls

Agent reply latency, from the end of the rep's clip to the first sound of the reply, on the 21 lines all
three arms played and answered:

| | Main | This branch | This branch, `semantic_jev` |
|---|---|---|---|
| p50 | 2087 ms | 2241 ms | 1458 ms |
| p95 | 2777 ms | 3123 ms | 2549 ms |
| NLU time p50 (model turns) | 922 ms | 1027 ms | 339 ms |

The branch is not faster than main here. Its Haiku calls were about 100 ms slower at the median, and up to
2.4 s (main: 1.9 s). One run per arm cannot separate that from the change.

| All turns | Main | This branch | This branch, `semantic_jev` |
|---|---|---|---|
| Early turns started | 25 | 29 | 31 |
| Used | 18 | 23 | 26 |
| Merged (words added while NLU ran) | 1 | 1 | 0 |
| Withdrawn | 6 | 5 | 5 |
| Why withdrawn | 2 same words, 3 words added, 1 changed | 3 words added, 2 changed | 5 words added |
| Acks played ("Mm-hm.") | 14 | 13 | 5 |

Main does not record a reason; it is read from the audited texts. No early turn with the same words was
withdrawn on this branch.

## The new `resume` call

The old scripts did trigger resumes, but almost always with new words. `resume` has three lines that trail
off into an "um", so Flux takes its early mark back and commits the same words. Most recordings do not
cause this; about 50 candidate clips were streamed to Flux to find three that do. Those clips are kept as they are.

## Limits and cost

- One run per arm. A difference of a few hundred ms means nothing.
- Both `resume` calls ended early on main and one did on the branch, so those lines are missing above. The
  agent asked about even payments three times and handed off. In two of them Flux heard "Correct." as
  "Current."; in the third Haiku did not read "Yes. All the same amount." as even payments. "Can I list the
  various options?" then counted as no answer.
- `numbers_haggle` says "December first", which is now in the past.
- Paid use: **about $0.50** of the $0.75 cap. Deepgram $0.32 for the three arms, $0.05 for two trial calls
  and $0.09 for clips and probes; Haiku about $0.02; Jev under $0.01. Estimated from call length, characters
  and tokens.

Command: `NLU_FIRST_STAGE=<off|semantic_jev> uv run python -m eval.voice --target pipecat-ui --claude-nlu
--calls numbers_easy,numbers_haggle,resume,resume --out ...`. Main's app code (`fa82457`) ran under this
branch's harness. Data: `main/`, `branch/`, `branch_jev/`; the last two have the per-turn timing table.
