# Eval evidence

Frozen offline and live eval results, committed so every number in the README
and [`DESIGN.md`](../DESIGN.md) can be traced to a file. Each folder is one run
(or one before/after pair) with a `summary.md` that names the command that
produced it. Per-run raw outputs under `eval/results/` stay gitignored. The engine gap reports
were made by `scripts/engine_gap_report.py` and the frozen take-home generator
`feasibility/legacy.py`, both removed in Phase 61; they are in git history up to
commit `25fd375`. The voice reports were made by `uv run python -m eval.voice`; the
browser-speech targets they compare against were removed in Phase 67 and are in git
history before it. The engine itself is described in [`ENGINE.md`](../ENGINE.md). Summary
titles name the build phase they were made in; the phases come from the
original [build plan](../history/PLAN.md).

| Folder | What it measures |
|---|---|
| [`strategy_20261213_p79b/`](strategy_20261213_p79b/summary.md) | Price strategy with the Phase 79 warning and final offer label on by default (Phase 79b): the reference for phase 80 |
| [`strategy_20261214_p80/`](strategy_20261214_p80/summary.md) | Price strategy, Phase 80: shrinking steps, adaptive anchor, warning raise, term trade, each flag alone and combined |
| [`strategy_20261215_p80c/`](strategy_20261215_p80c/summary.md) | Price strategy with shrinking steps and the warning raise on by default (Phase 80c): the reference for later strategy phases |
| [`strategy_20261213_p79/`](strategy_20261213_p79/summary.md) | Three price fixes (Phase 79), together and one by one, against the coverage baseline: warn before a handoff, label the last offer, round counters |
| [`strategy_20261213_coverage/`](strategy_20261213_coverage/summary.md) | Price strategy on the coverage set (Phase 78c), the baseline for phase 79: client budget × rep opening × rep floor × haggle style, with missed deals, money left and safety violations |
| [`strategy_20261212/`](strategy_20261212/summary.md) | Baseline of the price strategy per rep haggle style (Phase 78): settle rate, settled %, turns, handoff reasons |
| [`policy_eval_20261009_50/`](policy_eval_20261009_50/summary.md) | Latest offline policy eval (100 seeded calls, no keys); the README's policy table |
| [`policy_eval_20261009_46a/`](policy_eval_20261009_46a/summary.md), [`policy_eval_20261009/`](policy_eval_20261009/summary.md), [`policy_eval_20261006/`](policy_eval_20261006/) | Earlier policy evals, with example transcripts |
| [`ab_20261007/`](ab_20261007/summary.md) | A/B of the shipped agent against conversational replies, a ReAct agent and a model-only agent; adoption rule, decision and human check |
| [`recheck_20261009/`](recheck_20261009/summary.md) | Live re-check of the shipped agent with Claude Haiku reading the line |
| [`nlu_corpus.md`](nlu_corpus.md) and [`records/`](records/) | NLU corpus scores, one row per model and prompt, plus the raw per-line answers |
| [`nlu_haiku_20261008/`](nlu_haiku_20261008/summary.md), [`nlu_prompt_p42/`](nlu_prompt_p42/summary.md) | Haiku against Sonnet, and the prompt rewrite for Haiku |
| [`nlu_groq_20261009/`](nlu_groq_20261009/summary.md), [`nlu_cerebras_20261009/`](nlu_cerebras_20261009/summary.md) | The free fallback models on the current prompt |
| [`nlu_guard_20261008/`](nlu_guard_20261008/summary.md), [`nlu_phrase_guards_20261009/`](nlu_phrase_guards_20261009/summary.md), [`nlu_rules_20261009/`](nlu_rules_20261009/summary.md) | The code-side stance guards and reading rules, measured on and off |
| [`haiku_nlu_demo_20261008/`](haiku_nlu_demo_20261008/summary.md), [`claude_nlu_demo_20261008/`](claude_nlu_demo_20261008/summary.md) | Live latency and cost probes of the demo's NLU route |
| [`latency_20261007.md`](latency_20261007.md), [`latency_20261007/`](latency_20261007/) | Stage-by-stage latency before and after the template bank and key pool |
| [`voice_tuned_20261029/`](voice_tuned_20261029/summary.md) | Voice after turn-taking and interruption tuning (Phase 65), plus a long call and the less sensitive pause check (free Groq NLU) |
| [`voice_haiku_20261107/`](voice_haiku_20261107/summary.md) | The same voice run with Claude Haiku reading the rep, as on the demo; the README's voice numbers |
| [`voice_20261215_80b/`](voice_20261215_80b/summary.md) | Early turns kept after a resume when the words match: main, the branch, and the branch with the Jev first stage (Phase 80b) |
| [`voice_pipeline_20261029/`](voice_pipeline_20261029/summary.md) | First run of the server voice pipeline with real turns (Phase 63) |
| [`voice_hosting_20261030/`](voice_hosting_20261030/summary.md) | One relay-forced call through Cloudflare TURN (Phase 66): connect time, RTT, server peak RSS |
| [`voice_client_20261029/`](voice_client_20261029/summary.md) | The product UI's WebRTC client on laptop speakers (Phase 64): connects and plays, but `afplay` rep lines were mostly not recognized |
| [`voice_spike_20261028/`](voice_spike_20261028/summary.md) | Pipecat + Deepgram spike against the old browser-speech client: the go / no-go (Phase 62) |
| [`voice_baseline_20261028/`](voice_baseline_20261028/legacy-server-inject/summary.md) | The browser-speech client (vad-web, server Whisper, browser TTS) on injected audio, before its removal in Phase 67 |
| [`engine_v2_20261028/`](engine_v2_20261028/summary.md) | Finished engine v2 (Phase 61): offline policy eval identical to main, and the [engine benchmark](engine_v2_20261028/bench.md) in the agent's and both ranked modes |
| [`engine_v2_20261027/`](engine_v2_20261027/bench.md) | Engine benchmark before and after the exact search (Phase 57b), and per objective and fee policy (Phase 59) |
| [`engine_gap_20261027_full/`](engine_gap_20261027_full/summary.md) | Gap report re-run with the exact search: 0 engine misses on every set (Phase 57b) |
| [`engine_gap_20261025_full/`](engine_gap_20261025_full/notes.md) | Full-size hunt: where the take-home engine misses a legal plan or over-asks for extra money, against an exact reference (Phase 57) |
| [`engine_gap_20261023/`](engine_gap_20261023/summary.md) | Small-case gap report against a brute-force oracle: no miss (Phase 55) |

## Policy eval (oracle / template)

Offline policy gate: FakeLLM NLU oracle, template NLG, template sim phrasing.
No API keys. CI runs the same command on every push and PR:

```bash
python -m eval.run_eval --nlu oracle --nlg template --sim-phrasing template \
  --scenarios 100 --seed 7
```

The transcripts in [`policy_eval_20261006/`](policy_eval_20261006/) predate the
agent's opening line; see its [`NOTE.md`](policy_eval_20261006/NOTE.md).

## NLU corpus

Live scoring of hand-labelled lines in `tests/nlu_corpus*.jsonl`. Every run
writes one `## <LABEL>` row in [`nlu_corpus.md`](nlu_corpus.md) and its raw
per-line answers in [`records/`](records/README.md), which can be rescored
without any model call (`--from-records`). Regenerated by:

```bash
python -m eval.nlu_corpus --label BEFORE|AFTER
```

## Live runs and free-tier daily limits

Live evals that run several arms (such as the A/B) use the free-tier providers,
and their daily caps can stall a run partway through. Gemini's requests-per-day
limit resets at midnight Pacific time (about 12:30 IST). Groq's tokens-per-day
limit is a rolling 24-hour window, so it frees up gradually rather than at a fixed
time. Start multi-arm runs just after the Gemini reset, run at most two arms at a
time (as the A/B did with `ab_20261007/providers_split2.yaml`), and finish an
interrupted run with `python -m eval.run_eval ... --resume RUN_ID`, which re-runs
only the scenarios skipped for quota.
