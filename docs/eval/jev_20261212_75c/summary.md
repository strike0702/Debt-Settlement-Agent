# Phase 75c: the first stage on real calls, flag off and on

**Result: lines Jev reads get a faster reply, the median turn barely moves, and every scripted turn
still holds.** One run of two short calls per arm is too small to prove a speed-up for a whole call.
The flag stays off until the server check and the user's calls.

## Voice calls on this Mac

Two scripted calls (13 reply turns) through the product UI, recorded rep audio, Claude Haiku as the NLU
model, one run per arm. Times are from the end of the rep's speech to the first sound of the agent's
reply; the short "Mm-hm" ack does not count as the reply.

| | Flag off | Flag on |
|---|---|---|
| Reply starts, p50 | 1900 ms | 1832 ms |
| Reply starts, p95 | 2878 ms | 3121 ms |
| Turns where the ack (after 0.7 s) played | 8 of 13 | 6 of 13 |
| Turns read by Jev / Haiku / code | 0 / 11 / 2 | 5 / 6 / 2 |
| Paid reads, early reads included | 22 Haiku | 15 Jev, 12 Haiku (Jev decided 10 of 22 lines) |

The median turn is one Haiku read, so it hides where the change is. The same turns, grouped by who
read them in the flag-on run:

| Turns | Median, flag off | Median, flag on |
|---|---|---|
| 5 that Jev read (prices, "Yes, that works for us.") | 1964 ms | 1344 ms |
| 6 that Haiku read in both runs (rules, dates, goodbyes) | 2112 ms | 2755 ms |
| 2 read by code ("Correct.") | 846 ms | 788 ms |

- **The slower Haiku turns are mostly Haiku's own spread.** Four of the six never went to Jev, so the
  flag added only 15 to 35 ms to them; Haiku took 0.7 to 2.2 s per call across the two runs.
- **The two goodbyes ("No, that's everything, thanks.") do pay for both calls.** Jev is not sure enough
  to end a call, so Haiku reads them after it: about 250 ms extra.
- Jev took 243 to 330 ms per call, with no failure in the 15 calls.

**Price in the second call.** With the flag on, the agent agreed 65%, then closed at 59% after the rep
gave a first payment date. Every line was read correctly. The same readings fed in by code, with no
model and on the code before this phase, do the same: it is an older policy bug, reported separately.

## Scripted calls, flag on

**124 of 124 turns hold** (23 scripts). Of the 117 lines that reached the NLU, Jev decided 56 and Haiku
read 61; NLU p50 was 376 ms. One Jev call passed the new 600 ms limit and Haiku read that line.

## Footprint on this Mac

`uv run python -m eval.semantic_report --footprint --jev-probe 20`, in an environment with the main
dependencies only:

| | This Mac |
|---|---|
| Load the model and embed the examples | 1.0 s (16.7 s the first time, with the download) |
| Memory | +262 MB |
| Embedding per line, p50 / p95 | 3.0 / 4.4 ms |
| Jev round trip over 20 lines, p50 / p95 | 255 / 333 ms; 351 ms on a new connection |

The server's numbers are not known yet. Jev's round trip from Sydney matters most: near 600 ms, many
lines would wait for Jev and then go to Haiku anyway.

## Limits and cost

- One run per arm; 13 turns. A difference of a few hundred ms on one turn means nothing.
- The scripted dates (November 15, December 1) are now in the past. Both arms hear the same lines.
- Paid use: voice about $0.16, Haiku about $0.02, Jev under $0.01. **About $0.19** of the $0.75 cap
  (estimated from tokens, spoken characters and call length).

Commands: `[NLU_FIRST_STAGE=semantic_jev] uv run python -m eval.voice --target pipecat-ui --claude-nlu --out ...`
and `python -m eval.scripted_calls.run --nlu acts --first-stage semantic_jev --providers <Haiku only>`.
Data: `voice_off/`, `voice_on/`, `scripted_semantic_jev.json`.
