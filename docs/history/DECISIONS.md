# Decision record: engine v2 and the work around it (from 2026-10-22)

Why each choice was made, what the evidence was, and what is still open. One entry per
decision, newest last. Phase details live in `docs/history/PROGRESS.md`; the plan and its
revisions in `docs/ENGINE_PLAN.md`. Numbers here are copied from the reports cited.

---

## D1. Scope: which engine weaknesses to work on (2026-10-22)

**Question.** The engine was still the take-home code, vendored read-only. Its author had
listed its limits: (1) the candidate family is structured, not exhaustive; (2) ranking
serves only the firm (fee timing, then fewest payments); (3) "infeasible" comes with no
reason, so the agent brute-forces term alternatives (up to 24 × 100 engine runs).

**Options.** Exact search with a proof; client-first ranking; exact max % to the basis
point plus speed; why-infeasible and what-if.

**Chosen.** Exact search + proof, client-first ranking, why-infeasible + what-if. Not the
exact-max-% item (speed became a budget, not a goal).

**Why.** These three are the engine's own stated weaknesses and they change what the agent
does on a call (walk away from a legal deal; offer a plan that suits the firm only; offer a
term change without knowing why it helps).

## D2. Own the engine instead of wrapping it (2026-10-22)

**Options.** Keep `feasibility/` vendored and add new logic in the adapter, or make it an
owned package.

**Chosen.** Owned v2 (Phase 55). Same package name (11 importers unchanged), ruff-checked,
settlement % as integer basis points (`Offer.settlement_bp`, `CreditorRules.program_fee_bp`,
no float on any money path), the take-home `evaluate_offer` kept as a wrapper.

**Rule that replaced "read-only".** Every engine behaviour change ships with an oracle or
golden test and a PROGRESS note (CLAUDE.md).

## D3. Build the evidence before changing behaviour (Phase 55)

**What was built.**
- `Problem`: the client's ledger is simulated once per (client, rules, start date) with no
  creditor payments and no fee. A k-payment plan only subtracts its running totals and bank
  fees from that base ("prefix-cap identity", `feasibility/problem.py`, tested).
- Golden corpus: 5 fixtures, 7 scenarios × 100 bp, 600 seeded random cases; output frozen.
- Brute-force oracle (`tests/engine/oracle.py`): every plan legal under the assignment's
  rules, on small instances; checked against the independent validator.

**Result.** No behaviour change (golden byte-identical, eval identical). The affordability
scan got faster as a side effect: 16.1 → 6.6 ms median on the demo, same machine, because
the ledger is simulated once per scan instead of once per candidate.

## D4. The small-case gap report found nothing: hunt large cases first (2026-10-25)

**Evidence.** `docs/eval/engine_gap_20261023/`: on 85,000 small random cases plus a
random-cap sweep (k ≤ 8), the take-home family matched the oracle exactly: 0 false
infeasible, 0 later fee, 0 rescue over-estimates.

**Options.** (a) Build the exact search anyway, justified by client-first ranking;
(b) merge it into the ranking phase; (c) first find out whether misses exist at full size.

**Chosen.** (c), a dedicated hunt (Phase 57), before writing engine code.

**Why.** Do not fix a bug that has not been shown to exist; the result decides the scope.

## D5. The hunt: misses are real but narrow (Phase 57)

**How.** An exact reference solver at full size (`tests/engine/reference.py`, up to 24
payments, 4 levels). It searches a *dominating family*: every legal plan has a family member
whose running totals are never higher, and feasibility, fee timing and both rescue amounts
only improve when running totals drop. So the family is enough. For staircases each early
level only needs values in a small box above its floor (`[lo, lo + c_m/gcd(c_l, c_m))`);
the last two levels have a closed form. Checked against the oracle on 15,000 small cases
(0 disagreements) and against an unpruned run on 900 full-size cases.

**Findings** (`docs/eval/engine_gap_20261025_full/`):

| set | cases | false infeasible | worse fee timing | rescue over-ask |
|---|---|---|---|---|
| golden (fixtures, scenarios, 600 random) | 1,305 | 0 | 0 | 0 |
| random full size | 20,000 | 0 | 0 | 0 |
| adversarial | 20,000 | 2 | 2 | 21 |
| structural sweep (ledger built per miss) | — | 112 verified | | |

- Every miss: staircase, ≥ 3 levels, minimum-payment tiers, tight cash.
- Mechanism: the take-home pins early levels at their floors; when the leftover sum is in a
  residue class the last two runs cannot absorb (runs sharing a factor, e.g. 1, 2, 2), that
  composition is dropped, and tiers stop other compositions from covering it.
- Worst case: the engine said infeasible and asked for a $161.78 lump sum when a plan with
  no extra money existed. Another: $44.00 asked where $14.18 was enough.
- Proved exact: even plans, balloon plans, staircases with ≤ 2 levels.
- Not proved: completeness without tiers (0 misses in 12,483 tier-free draws; a conjecture).

## D6. Fix it in one phase, rescue included (Phase 57b, 2026-10-27)

**Options.** Port the fix with exact rescue in one phase; keep search and rescue separate;
skip the fix and document the gap.

**Chosen.** One phase (old Phase 58 merged in): the same dominating family gives exact
lump sum and monthly increase directly (they are monotone in running totals).

**Result** (`docs/eval/engine_v2_20261027/bench.md`):
- 0 misses against the reference on golden, 20,000 random, 20,000 adversarial and all 130
  known witnesses; golden byte-identical; agent eval identical call for call.
- Much faster, not slower: worst golden scan 10.75 s → 78 ms; adversarial p95 2.9 s → 63 ms;
  demo 3.6 → 1.9 ms. The old path simulated about 7,000 candidates per settlement point.
- Deviation accepted: the old code path for even/balloon/≤ 2 levels was replaced too (it was
  the slow part); same winner by proof and on 5,600 random cases.
- Open: 6 of 2,000 adversarial scans over 150 ms (max 220 ms); plans with 6–8 levels take
  1–4 s.

## D7. Two rankings, measured before choosing (Phase 59)

**Built.**
- `fee_first`: exactly the take-home ranking (fee as early as possible).
- `client_first`: largest cushion, then the smallest largest payment, then fee-first.
- Optional `proportional` fee policy: fee collected never runs ahead of the share of the
  debt paid, modelled on the FTC Telemarketing Sales Rule advance-fee provision
  (16 CFR 310.4(a)(5)(i)); described as a stricter per-debt model, not legal advice.

**Measurements that changed the design.**
- "Money left after the fee" as the cushion tied across all plans in 40% of golden cases,
  because a front-loaded fee fills each window to its minimum. Cushion was redefined as the
  lowest balance with the whole fee set aside.
- "Smallest largest payment" is not monotone in running totals, so it needed its own search
  and proof; 0 mismatches against the oracle on 4,449 feasible cases.
- Proportional fee timing is not monotone either: exact only over the family (short of the
  best in 3.3% of small cases) and slow (up to 50 s per scan). Opt-in only.

**Effect of client-first on the agent.** Same outcome on all 100 eval calls; deals averaged
8.3 payments instead of 3.0; median cushion $800 vs $237; but the client pays a median $19
(max $38) more in bank fees per deal.

## D8. Fee-first default, per-firm soft cushion set per call (2026-10-27)

**Question.** Ship client-first as the agent's default?

**Chosen.** Fee-first stays the default. Each firm sets a minimum client cushion
(`firm.json` `min_cushion_cents`), which the operator can change for a single call in the
Debt negotiator view.

**Hard or soft.** Soft: the engine first looks for a plan that keeps the cushion; if none
exists at that price it falls back to the best plan without it. The agent's highest
affordable offer does not move. (A hard rule would lower the agent's ceiling.)

**Per call, firm default.** Not stored; no settings store or accounts. The rep never sees
it and it never reaches the language model (client-protection policy is private).

**Why.** Client-first's cushion came with extra bank fees; whether that trade is right is a
firm's policy, so it becomes a firm setting rather than a hard-coded ranking.

## D9. Leftover cleanup and what manual review caught (Phase 56)

**Planned items.** Equal-steps wording in the trace, no "1 payments", scenario cards and
expected outcomes, `.env.example`, mic stops after a handoff, the term-change row shows the
term asked for (not the rep's price), phone card scroll, screenshots.

**Found only by using it in the browser.**
1. A review server left running in offline mode (fake language model) made calls go silent.
   Underneath was a real gap: the console stored server errors but never showed them. Fixed:
   a plain error line in both views, raw message in the operator view only.
2. Voice: phantom rep lines ("and payment, payment, payment…") and the agent cutting
   itself off. Cause: Chrome's echo cancellation does not cover the browser's own speech, so
   the agent's voice reached the mic; Whisper, primed with domain words, turned echo/noise
   into those words. Fixed on both sides: drop low-confidence or hint-word-only
   transcripts on the server; a 0.7 s echo tail and stricter interruption rules while the
   agent talks. The thresholds are reasoned, not yet tuned on real laptop audio.

## D10. Late start date: working as designed, left as is (2026-10-27)

The console shifts scenario dates near today; the client's last savings draft lands on
May 15, 2027, and nothing can be scheduled after it, so a June 30 start cannot work. The
agent proposed April 30, the latest month-end before the last draft. Known weaknesses, not
fixed by decision: the agent does not tell the rep why the date fails, and it only tries
month-end dates (skips May 15).

## D11. Cushion field shows its state with a border (2026-10-28)

Review of the operator field went through three rounds: help text under the field →
tooltip (hover and keyboard focus); an "accepted" text label → removed as too much text;
final: no focus ring, border green when the value is accepted (Enter or blur), grey while
editing, red when invalid, with a visually hidden status for screen readers since colour
alone carries the state.

## D12. Voice: overhaul instead of tuning (2026-10-28)

**Evidence.** After three rounds of fixes (echo guard, Whisper hallucination filter, stricter
barge rule) live voice was worse: browser STT heard nothing, server STT trimmed the first
words ("One hundred twenty dollars" → "20$"), and replies took about 3.5 s.

**Diagnosis.** The browser's own speech (`speechSynthesis`) is not an echo-cancellation
reference in Chrome, so the agent heard itself; every guard against that echo also ate real
speech. Batch Whisper per clip and silence-only turn detection add latency and errors.

**Chosen** (`docs/VOICE_PLAN.md`): Pipecat inside the FastAPI app, WebRTC audio (so echo
cancellation works), Deepgram Flux (streaming STT with model-based end-of-turn) and Aura-2
(streaming TTS), free Cloudflare TURN for the hosted demo. The orchestrator stays the only
decision maker; "what the rep heard" comes from audio actually played. A measurement harness
and a spike come first (Phase 62), with a go/no-go.

**Alternatives rejected.** Staying free (Groq Whisper + browser speech, rebuilt client):
cannot reach production latency or reliable echo cancellation. Our own WebSocket pipeline:
more code and risk for the same result. Speech-to-speech models: would let a model decide
moves, against the core rule.

**Phase 56 handling.** Merged without its browser voice tuning (reverted); the server-side
Whisper filter, stale-speech fix, unheard-turn rollback and fragment merge stay.

## D13. The engine explains a miss and answers what-if (Phase 60, 2026-10-28)

**Built.** `feasibility/explain.py` returns why a price does not fit: reason (`floors`,
`segments`, `cash_short`, `fee_short`, `horizon`), the binding date, the exact shortfall and
the closest payment count. `feasibility/whatif.py` answers "would this term change make it
fit" on a shared `Problem`, so the agent's term suggestions no longer rebuild and rescan.

**Checks.** The shortfall is exact: added as a credit on the binding date it makes the
oracle feasible, one cent less does not (400+ small cases). The agent's term suggestions are
unchanged on all 165 recorded calls (0 differences), and faster (p50 3.2 → 2.1 ms per turn,
cold 13 → 1.6 ms). The explanation is private: operator trace only, added to the leak
blocklist, never an NLG fact, never on the rep stream.

**Not done by choice.** The engine can test structure and segment changes, but the agent's
policy does not propose them yet.

## D14. Keep the code-side number check; read back what it cannot confirm (2026-10-29)

**Question.** After the first Pipecat voice calls misread spoken amounts ("hundred and twenty
dollars" → $20; "a hundred and twenty dollars" not understood, then a handoff), should the agent
drop the code-side number reader and trust the LLM's reading?

**Chosen.** Keep it, fix the reader for spoken forms (Flux returns words, Whisper returned digits),
and add a fallback: a value the model read but the code cannot confirm is read back to the rep
("Just to confirm, a $120 minimum payment?") instead of re-asking.

**Why.** The reader does two jobs: short answers skip the LLM (about 1.5 s saved per turn), and
every amount the model extracts is confirmed against the rep's own words, which guards against
invented or misread money. The read-back keeps the model's reading useful without ever acting on
an amount the rep has not confirmed.

## D15. Voice turn-taking: pause on voice, decide by words (Phase 65, 2026-10-29)

**Barge-in: pause on local VAD, then decide by words (user decision).** Asked with numbers:
the agent stopped about 1.5 s after a real interruption (words needed first). Options were
to accept that, stop on any voice (fast, but every "mm-hmm" and echo cuts the agent off),
or pause on voice and let Flux's words decide. Chosen: pause. Silero VAD runs on the server
only while the agent talks. A barge stops and drops the rest; a backchannel, or nothing
within 0.6 s of quiet, resumes where it paused. Cost: a short hiccup on "mm-hmm".

**Filler only when the reply is really late (measured).** A filler 1.5 s after the final
made most LLM turns (reply 1.5 to 2.9 s after the final) wait behind it, and its silence
invited the rep to speak over the late reply. It now starts 3.0 s after the final.

## D16. Less sensitive pause; new voice becomes the default (2026-10-29/30)

**Question.** On the user's laptop the pause fired on background noise and speaker echo, so
the agent stuttered. Latency was fine. Reduce sensitivity, and at what cost?

**Chosen.** The pause detector (not Flux) needs Silero confidence 0.75, loudness 0.7 and
0.3 s of speech, and listens only while agent audio is actually playing. All three are
settings (`VOICE_VAD_CONFIDENCE`, `VOICE_VAD_MIN_VOLUME`, `VOICE_VAD_START_S`).

**Cost.** A real interruption now stops the agent about 0.66 s after speech starts (was about
0.46 s); backchannels paused 0 of 2 on the recorded clip. After the user's re-test
("it's better now") `VOICE_STACK=pipecat` became the default; `legacy` stays selectable
until Phase 67 removes it.

## D17. Legacy voice removed; text mode acks what the rep read (Phase 67, 2026-10-30)

**Question.** With the browser-speech client gone, who acks the agent's lines in a typed call?
The old client spoke every `say` with `speechSynthesis` (also in text mode) and acked it. The
WebRTC client never acks: the server acks what it played. So on main, with voice off, a typed
reply found the agent's last turn still unheard, barged it with nothing heard and rolled it
back (ADR 4), and a deal's agreement never committed.

**Chosen.** The browser acks while voice is off. The opening waits (the rep may still turn
voice on, and the server then speaks it); the rep's first typed line acks it first, and after
that each line is acked as it arrives. While voice is on the server keeps acking and ignores
client acks. The socket protocol is unchanged (`sentence_done` / `barge_in` stay for this,
scripts and tests).

**Alternatives rejected.** Server auto-ack whenever no voice session is attached: the opening
would be acked before voice can join, so turning voice on would never speak it, and the
socket tests that drive acks by hand would change meaning. Acking only on the rep's next
line: the agreement, eval and phase panels would lag one turn.

**Kept** (they started in the legacy era but the Pipecat path uses them): heard tracking,
rollback of unheard turns and fragment merge (Phase 56), `speech_dropped`, the voice budget,
the voice harness's WebRTC targets, and the frozen voice reports under `docs/eval/`.

## D18. Instant ack in a neutral word; cache only number-free sentences (Phase 70, 2026-11-07)

**Question.** With Claude Haiku reading the rep, the first reply audio was 2.5 s p50 after the
rep stopped (end of turn 0.5 s, NLU 1.3 s, TTS first byte 0.35 s, playback 0.3 s). How to make
the agent sound present sooner without letting a model or a canned line decide anything?

**Chosen (user, 2026-11-07).** (1) An instant ack on model turns: a short pre-rendered sound in
the agent's own Aura-2 voice, "Mm-hm." or "Right.", never "Okay", "Sure" or "Got it": after a
price those can sound like agreeing to it (the premature-commitment guard exists for that). It
commits nothing: no sentence id, no heard tracking, no transcript line, no rollback effect. (2)
An exact-text audio cache for sentences with no digits and no number words. Sentences with
numbers always go to live TTS; no splicing of cached words around a live number.

**Why.** The ack moves the first sound to about 0.75 s (warm p50, was 2.5 s) without touching
what the agent decides or says. Number splicing would save more on these calls but joins two
recordings mid-sentence (audible seams, prosody that no longer fits) on exactly the words that
matter most; the cache only serves lines that are word-for-word repeats.

**Rules added while measuring.** No ack in a turn that interrupted the agent (the rep is usually
still talking: "Hold on. That is too low..."). Evidence:
[`docs/eval/voice_ack_20261107/summary.md`](../eval/voice_ack_20261107/summary.md).

**Follow-up (user listening check, 2026-11-07).** At 0.15 s the ack was followed by about 3 s of
silence before a live reply. The ack now waits 0.7 s from Flux's confirmed end of turn (setting
`voice_ack_delay_ms`); no ack if the reply starts first or the rep starts talking again.

## D19. NLU v2: typed acts plus call context instead of flat flags (2026-11-07)

**Question.** Two live Haiku calls failed in ways no test had covered: the agent accepted 75%
after the rep said 73 (the model returned no number; the policy reused the last final ask), and
the tier dialogue broke on natural phrasing ("that's all the tiers" ended the call). Patch each
case (a Phase 68b), or change how the NLU reports a turn?

**Chosen.** Redesign: the model returns a short list of typed acts from a closed set (about 17
types, including `unclear`), each with its own fields and a quote, and receives a PUBLIC summary
of the call state (phase, what we await, asks and offers on the table, the list being collected).
Code still owns every number, with a new rule that every number in the line must be claimed by a
verified act or the turn cannot act on older values. Coverage is tested as a grid of phase × act
type rather than by conversations. 71a ships it behind a flag with a converter and an A/B on
Haiku under a rule written first ([`docs/NLU_PLAN.md`](../NLU_PLAN.md)); 71b moves the policy to
acts. No interim 73-vs-75 patch: the demo is not shared before 71 lands (user).

**Why.** Flat flags have no meaning of their own, so conflicts are settled by a priority order
and each new situation adds a flag that can break an old one; the model also lacked the context
that makes "seventy three" a price and "that's all" the end of a list. Shorter structured output
should also cut the live NLU time (about 550 output tokens, 3 s).

## D20. Host the voice demo on AWS EC2, not Render free (2026-10-30)

**Question.** After Phase 66 the hosted voice connected through TURN, but the user heard slow,
choppy agent speech, late transcripts and missed words on Render. Render's free metrics showed
nothing. Upgrade Render, or move?

**Evidence.** Pipecat does per-frame audio work in Python (Opus decode/encode, Silero VAD,
resampling). The same build on an EC2 t3.small averaged 12% and peaked at 35% of 2 vCPU during
a 2-minute call (about 0.7 of a CPU), against Render free's 0.1 CPU. The user's call there
"felt as good as on my laptop".

**Chosen.** One t3.small in the account's Region (ap-southeast-2), on the AWS free plan's
credits (about $23 a month): Caddy for HTTPS on an sslip.io name, systemd, SSH from the owner's
IP only, no inbound UDP (stateful security group plus the browser's TURN relay), IMDSv2. The
server's own ICE is STUN only (`VOICE_SERVER_TURN=false`): it has a public IP, and aioice's
TURN channel bind against Cloudflare failed with 401. Render stays as a text-only mirror.
Details: [`docs/DEPLOY_AWS.md`](../DEPLOY_AWS.md).

## D21. Private-info recall no longer blocks NLU v2 adoption (2026-11-07)

**Question.** NLU v2 (acts) failed its pre-registered rule on one line: "what does the client have
left after rent each month" read as a plain question (private-info recall 39/40). It passed the
scripted negotiation calls 63/63 against 49/63 for the flat schema. Keep the criterion?

**Chosen (user).** Drop it as a blocker, keep reporting it. For this demo what matters is that
ordinary negotiation turns go smoothly. A miss cannot leak a private figure: the reply prompt never
sees PRIVATE facts and `rendered_guard` blocks private values in speech, so the cost is a generic
answer instead of an explicit refusal.

**Recorded as an amendment made after the result**, not a quiet rule change. The 71a-2 rule
([`docs/NLU_PLAN.md`](../NLU_PLAN.md)) adds a fresh held-out negotiation set frozen before tuning,
because 71a tuned its prompt on the main corpus.

## D22. Adopt NLU v2 (acts) although its rule failed narrowly (2026-11-07)

**Question.** The 71a-2 rule required every scripted turn to pass. Acts held 91 of 92 (flat 77 of
92); the one miss, a rule revision after a proposal ("six payments max, not eight"), fails on flat
too and comes from a code cue both schemas share. On amounts, acts dropped a "$900 total" restating
"Fifty percent" in the counted run; the agent would still have negotiated on 50%, and the converter
fix passed on a re-run made after the result. Keep flat, or adopt?

**Chosen (user).** Adopt acts as the default now; fix the shared revision cue in 71b.

**Why.** The user's priority is smooth ordinary negotiation, and on the evidence written to test
exactly that (scripted calls and the frozen held-out negotiation set) acts is better or equal
everywhere. Recorded as a second amendment made after seeing a result, like D21: the rule was not
met as written.

## D23. The policy dispatches acts by meaning, not by a flag priority (2026-11-08)

**Question.** With acts adopted (D22), Phase 71b moves `decide()` onto the verified acts.
In what order should a line's acts be read, and what happens to an act the current phase
has no use for? The old cascade answered both with a fixed priority over about 20 flags
(`wants_to_end` above tier collection, so "that's all the tiers" ended the call).

**Chosen.** One handler per act type in a written order by meaning
(`app.agent.policy.cascade.DISPATCH_ORDER`): the turn cap, then safety acts (hostility,
private-info ask, commitment demand), then the call state (after a proposal, a stalled
call), then the acts that answer themselves (schedule question, explicit `end_call`, a
`final` price whose number went unread, `unclear`); every other act is folded into belief
or the tier draft and the phase flow answers the whole line. Conflicts are written once
(an accept beats a goodbye in the same line; "that's all" closes an open list, not the
call; an accept with a new number is that number; the later of two prices stands). A line
made only of acts the phase cannot use is asked about (`act_unusable`), never dropped.
The order was chosen so the simulator's ground truth decides exactly as before: the
offline oracle eval is identical to main on every turn.

**Why.** An order by meaning is one list a reader can check, and a new act type gets a
place in it rather than a new flag that can shadow an old one. Keeping the oracle eval
identical shows the move to acts changed no negotiation rule; the grid test (every phase
× act type, plus the empty line) shows no act falls through without a legal move.

## D24. A repeat request re-says the last move (2026-11-08)

**Question.** In a live call on Claude Haiku the rep said "Sorry. Can you come again?" after our
offer, and the agent asked the rep to say it another way. The agent had a path for not
understanding the rep, but none for the rep not hearing the agent.

**Decision.** A new act, `repeat_request`. It says the last move again from the same facts, with
a fixed "Sure." lead and no LLM wording. It changes no negotiation state: no ladder step, no phase
change, no no-progress or repeated-question count, and a pending read-back or tier item stays
pending. A second repeat in a row gives the key fact or the open question only. A line that also
carries a rule or a price is handled by that content, and the repeat is ignored.

**Evidence.** Scripted calls on Haiku 124/124, including the live transcript. All 8 repeat
phrasings in the corpus read as `repeat_request`, none of the 4 near-misses did, and the oracle
eval's decisions match main's
([report](../eval/nlu_v2_20261108_73/summary.md)).

**Why.** Saying the same facts again cannot move the bargain, so a rep who misheard loses nothing
and the guards that count stalled turns are not spent on the agent's own audio. The turn cap
still bounds a rep who keeps asking.

## D25. Voice text is revealed at an estimated pace; Aura-2 gives no word timestamps (2026-11-09)

**Question.** In voice mode the agent's reply appeared whole as soon as the turn was decided, so the
rep read ahead of the voice, and after a barge the bubble still showed words never spoken. How
should the words follow the audio?

**Decision.** Estimate. The server marks when each sentence's audio really starts, ends or is cut;
between those the browser reveals words from a small table of milliseconds per letter, with extra
for dollar amounts, percentages and other numbers. The end event catches up. A cut keeps the words
that fit in the audio that played, and drops the rest with a cut-off mark. The stored transcript,
the operator trace and the heard split do not change.

**Evidence.** The table was fitted on 30 demo sentences (median error 357 ms on a held-out sentence).
On one call, the last word came a median of 128 ms before the end event, and at most 529 ms from it
([report](../eval/voice_reveal_20261109/summary.md)).

**Why.** Word timestamps would need another TTS provider, for a display detail. The error stays
inside one sentence, since a sentence never shows before its audio starts, and the rep cannot read
ahead by more than that.

## D26. Server admin through Session Manager; no inbound SSH (2026-12-03)

**Question.** SSH was open to the owner's single IP, and that IP changed three times, so each change
meant editing the firewall rule before deploying. How should the server be reached?

**Decision.** AWS Systems Manager Session Manager. The instance has a role with only
`AmazonSSMManagedInstanceCore`; SSH runs inside a Session Manager tunnel (`ssh dsa`), so the
deploy script and the key are unchanged; the port 22 rule is removed. Only 80 and 443 are open.

**Why.** Access follows the AWS sign-in instead of an IP address, nothing listens for SSH on the
internet, and session starts are logged in CloudTrail. Session Manager has no charge for EC2. The
cost is a local plugin and an `aws login` before a session; the EC2 console's browser shell and a
temporary port 22 rule remain as fallbacks.

## D27. A decision model in front of Haiku for NLU: tested, not adopted (2026-12-12)

**Question.** Could TypeSafe Jev, a model that answers typed questions with probabilities, decide
the simple rep lines and so cut NLU time, with Haiku reading the rest?

**Result.** Tested offline under a rule written first. Scripted calls held 124/124 and held-out
negotiation stayed level with Haiku alone, but Jev was sure enough to decide only 36 of 205 lines,
and the others pay for both calls: the median NLU time rose from 902 to 1122 ms, where the rule
needed a drop of 30%. The rule also fails on one false `end_call` that our own closing cue
adds with or without Jev.
Nothing is enabled; `NLU_FIRST_STAGE` stays `off`
([report](../eval/jev_20261212/summary.md)).

## D28. A local shortlist and one Jev question in front of Haiku: result (2026-12-12)

**Question.** D27's design asked Jev about every act and it decided 18% of lines. Does one question
over a few likely acts, picked by a small local embedding model, decide enough lines to cut NLU time
and cost, with Haiku called only as the fallback?

**Result.** Measured offline under a rule written first. It decided 101 of 200 live main-corpus lines
and 29 of 43 fresh held-out lines. Median NLU time fell from 852 to 383 ms and from 859 to 287 ms, cost
per line by 38% and 53%, accuracy stayed level, and scripted calls held 124/124. The rule still fails
as written: it asks for zero filler lines read as an accept, and Haiku misreads one (f27), alone and
as the fallback. The main-corpus median also rests on two lines. Nothing is enabled;
`NLU_FIRST_STAGE` stays `off` ([report](../eval/jev_20261212_75b/summary.md)). Adoption is open: the
user decides.

## D29. The first stage is ready behind a flag (2026-12-12)

**Decision.** The user accepted D28's result. `NLU_FIRST_STAGE=semantic_jev` now works in the app, but
it stays `off` by default: it goes on for the hosted demo only after a check on the server (memory, and
Jev's round trip from Sydney) and the user's own calls.

- **Never worse than Haiku alone for the rep.** While the model loads, with no key, or when Jev fails,
  is rate-limited or takes over 600 ms, Haiku reads the line, and the audit log says why.
- **One daily cap.** Jev spends from `CLAUDE_DAILY_BUDGET_USD`, not a cap of its own: at $0.042 per
  million tokens a line costs about $0.00004, and one number is simpler to reason about. The cost: when
  the cap is reached, both stop and the free chain reads.
- **The "under 10% is misheard" guard is gone.** Its only case was "fourty five percent" read as 5%;
  the number reader now knows that spelling.

**Evidence.** On two voice calls per arm, turns Jev read got their reply in 1344 ms instead of 1964 ms
(median of 5), while the median over all 13 turns hardly moved (1900 to 1832 ms): rules, dates and
goodbyes still go to Haiku. Scripted calls held 124/124
([report](../eval/jev_20261212_75c/summary.md)).

## D30. Negotiation strategy picks, judged by an offline strategy eval (2026-12-12)

**Question.** A live call where the rep said "minimum seventy five" made the agent hand off at once.
Which ideas in [`strategy_ideas.md`](../strategy_ideas.md) do we build, and how do we know they help?

**Decision (user).** Build #1+#12 (warn once, hand off on the repeat), #11 (label the last offer), #8
(round numbers), #15 (strategy eval), #3 (trade terms when stuck), #5/#7 (shrinking steps, anchor), #9/#10
(reasons) and #13 (conditional offers), in the order of [`plan.md`](../plan.md). **#2 is rejected: we never
offer above the accept line** (75% of the client's max), because the client would pay more.
#4 and #14 were not offered this round.

**How changes are judged.** Phases 79 and 80 run `eval.strategy_report` against the Phase 78 baseline
([report](../eval/strategy_20261212/summary.md)) under the adoption rule in `plan.md`, written before any
run. A change that fails stays behind a config flag, with the result recorded as it is.

**Evidence.** In the baseline, 115 of 200 bluffing reps (57.5%) end in an `above_accept_line` handoff.
All 115 would have taken a number at or below the line.

**Amended (user, 2026-12-13, before any Phase 79 run).**
- *Matched calls.* "No paying more" is judged only on calls that settle in both runs, matched one to one:
  the average agreed % may rise by at most 1 point, and by at most 2 in any cell. Calls that newly settle
  count toward the settle rate only. Why: saved deals close near 62-65%, so saving all 115 bluffers at 65%
  would move the pooled average by +1.36 points while no call pays more.
- *Coverage set.* The eval must cover all types of cases, so Phase 78c crosses client budget, rep opening,
  rep floor and haggle style (132 possible cells × 5 calls, plus 30 safety calls). Its
  [baseline](../eval/strategy_20261213_coverage/summary.md) replaces Phase 78's as the reference. Why: in
  the 78 set 179 of 200 clients could afford 100%, and only bluffers opened above the line.
- *What it shows.* 71 of 390 possible deals are missed: 60 bluffers that opened above the line, and 11
  holders / steppers that opened 10+ points above it and ran into the 6-counter limit. Safety violations: 0.

## D31. Warn before a handoff, label the last offer, round counters: measured, first two adopted (2026-12-13)

**Question.** Do the three quick fixes of Phase 79 pass the adoption rule in [`plan.md`](../plan.md)?

**Result** ([report](../eval/strategy_20261213_p79/summary.md), coverage set, 690 calls, seed 7).

| Flag (off during the test) | Verdict | Why |
|---|---|---|
| all three on | fail | one cell pays 3.25 points more (limit 2); bluffers 30 → 76 of 90 |
| `warn_before_handoff` | **pass** | bluffers 30 → 78 of 90; no settled call changes price; 0 safety violations |
| `label_final_offer` | fail as written | wording only, so bluffers stay at 30; no number changes |
| `round_counters` | fail | the same cell, +3.25 points; saves no deal |

**Recommendation.** Turn on `warn_before_handoff`. Turn on `label_final_offer` with it, as a wording choice:
the two together give the same 690 calls as the warning alone, but the eval cannot show that the label helps.
Leave `round_counters` off.

**User decision (2026-12-13).** `warn_before_handoff` on by default, `label_final_offer` on by default,
`round_counters` off (retested with Phase 80's step sizes). Done in Phase 79b, with the tests the user approved
changing listed in [`PROGRESS.md`](PROGRESS.md). The run with the new defaults
([report](../eval/strategy_20261213_p79b/summary.md)) matches the Phase 79 "warning + label" run exactly, and
it is the reference for Phase 80.

**Choices made before the run.**
- *Rounding skips the top of our range.* With a limit of 68%, rounding the last step to 65% would lose a rep
  whose floor is 67%, and "the best I can do" would not be true.
- *An opening warning says "We can offer ...", not "We're still at ..."*, because no offer stands yet.
- *The warning counts as a counter.* With all 6 used, a firm number above the line hands off as before.

## D32. Concession shape, warning raise, term trade: measured and decided (2026-12-15)

**Question.** Do the four price moves of Phase 80 pass the adoption rule in [`plan.md`](../plan.md)?

**Result** ([report](../eval/strategy_20261214_p80/summary.md), coverage set, 690 calls, seed 7, against
Phase 79b: 367 of 390 possible deals settled, 23 lost to `max_counters`).

| Flag (all off when measured) | Verdict | Settled | `max_counters` losses | Why |
|---|---|---|---|---|
| `shrinking_steps` | fail | 390 | 0 | 6 cells pay more than 2 points extra (worst +3.40); average +0.46 |
| `adaptive_anchor` | fail | 367 | 23 | 9 cells over the limit (worst +5.00); saves no deal |
| `warn_with_raise` | **pass** | 368 | 22 | average -0.01, worst cell +0.60 |
| `term_trade_when_firm` | **pass** | 367 | 23 | 126 offers, none taken; no price changes |
| `shrinking_steps` + `round_counters` | fail | 390 | 0 | 4 cells over the limit (worst +5.20) |
| `warn_with_raise` + `term_trade_when_firm` | **pass** | 368 | 22 | the same as the warning raise alone |

Safety violations 0, no new handoff reasons and main oracle eval PASS in every run.

**Recommendation.** Turn on `warn_with_raise`. Leave `term_trade_when_firm` off until live calls show that reps
take it: the simulated rep cannot value a better term, so the eval shows no harm, not a benefit. Leave
`adaptive_anchor` and `round_counters` off. Leave `shrinking_steps` off under the rule, but it is the only
change that ends the `max_counters` losses, so the trade-off is worth a look: 23 more deals for 0.46 points
more on the average call that already settled.

**User decision (2026-12-15).** Applied in Phase 80c.
- `warn_with_raise`: **on** by default. It passed the rule.
- `shrinking_steps`: **on** by default. This is a **user override of the adoption rule, made after seeing the
  result**: it failed the per-cell limit (6 cells, worst +3.40; matched average +0.46), and is adopted because
  it saves all 23 deals lost to the 6-counter limit.
- `round_counters`: **removed**, flag and code. It failed twice, also with shrinking steps.
- `adaptive_anchor`, `term_trade_when_firm`: stay **off**; the code is kept.

**The two together** ([report](../eval/strategy_20261215_p80c/summary.md), informational): 390 of 390 settled,
0 `max_counters` losses, matched average +0.49, 7 cells over +2 points (worst +4.00, full/near/well_below/bluffer).

**Choices made before the runs.**
- *The shares 1/2, 1/3, 1/6 are of the whole gap*, as in `plan.md`, so the third raise reaches the target. The
  phase prompt says "remaining gap"; run once for information, that reading fails too and loses one deal.
- *One hold per call with shrinking steps*, and a warning counts as it. Otherwise the holds use up the limit.
- *"Near the line" is 5 points* above or below (`ladder.NEAR_LINE_BP`).
- *A warning on the opening number has no raise*: no offer stands yet.
- *A yes to a term trade agrees to the term and the price together*; a no without a lower ask hands off as
  `above_accept_line`.

## D33. Keep the early turn when the words match, even after a resume (Phase 80b, 2026-12-15)

**Question.** On the user's call of 2026-12-14, Flux called the turn over early, took it back, then committed
it 1.2 to 1.4 s later on 3 of 6 turns. We threw the early reading away each time and paid about 1 s for a
second Haiku read. One of the three had the same words. Can we keep that reading?

**Decision.** Yes: the committed words decide, not the resume. The same words give the same turn, and nothing
of an early turn is spoken or shown before the commit, so there is nothing to undo. One exception: if the rep
barged in since the early turn started, it may have been rolled back, so the committed text runs again.

**What counts as the same words.** Only case and the punctuation around a word may differ ("options" and
"options?"). The old check dropped digits, so "65 percent" and "55 percent" looked the same; now they differ,
and the check that merges added words uses the same rule.

**Not done: a trailing plural** ("Even payment" and "Even payments."). One letter can change the terms: "we
need the payment" is a lump sum, "the payments" is a plan. It was one turn in six on one call, so the gain is
too small for that risk.

**Evidence** ([report](../eval/voice_20261215_80b/summary.md)). On such turns the reply was ready 821 and
1280 ms after the commit on main, and 4, 4 and 850 ms after it on the branch. The whole-call median did not
improve (2087 against 2241 ms, one run each): Haiku's spread is larger than the gain. With the Jev first stage
it was 1458 ms.

## D34. An unread number never acts on an old price; questions are not failed answers (Phase 81, 2026-12-15)

**Question.** On the 80b voice run Flux split "Sixty five percent is / the lowest we can go." The first half
had a number no act claimed, and we answered "Yes, 70% works." On another call "Can I list the various
options?" counted as a failed answer to a read-back, and the third ask handed the call off. Separately, the
black-box session found that a rep who repeats 70% (below our 75% line) was handed off one raise before 70%.

**The path.** After a final counter, the ladder's `rep_firm` rule accepts when the standing ask has not gone up.
It never checked that the rep had restated the ask, so any line without a price, this stall included, took the 70%.

**Decision: unread number.** While a number in the line is unread and no price was read, the agent may not
accept, confirm, counter, restate or hand off on an older value. It says "Could you finish that, or say the number
again?" (`unaccounted_number`). One check on the chosen move covers every path, not only `rep_firm`. The question
stays open until the rep gives something new, so "the lowest we can go" alone does not accept the 70% either. A yes
beside the unread number is dropped too, unless the number is one we just said ("Yes, fifty nine percent works").
Answers the rep asked for (the schedule, a repeat) still go out.

**Decision: dangling fragment.** A final with no end punctuation that stops on *is, are, and, or, at, of, to, the, a,
an, for, than, about* or *around* waits up to 1.2 s for the rep to speak again, then for that final (at most 4 s),
and the two run as one line. The plan suggested 700 ms; on the real call Flux reported the second half 0.96 s after
the first, so 700 ms would have missed it. The early turn's NLU (about 1.1 s) runs during the wait, so little is lost.

**Decision: go-ahead.** A question, or "let me list / go over / explain ...", during a read-back or field ask gets
"Sure, go ahead ..." and counts toward neither guard, at most twice per question. "Let me check with my manager"
stays a stall and still counts: there is nothing to go ahead with, and a stalling rep must still be handed off.

**Decision: repeated price.** The no-progress guard does not hand off when the rep restates an ask at or below the
line and the ladder's next move raises or accepts. Only on a restated price: letting it cover stalls made us raise
against a rep who had said nothing.

**Evidence.** Scripts `neg_split_number`, `neg_question_during_readback`, `price_repeated_below_line`. The 100-call
oracle eval passes with every call's moves and wording unchanged. Not re-measured on live voice or a live model.

## Process choices

- Each phase runs in its own git worktree with a paste-ready prompt; phases that touch the
  same files run in sequence.
- Every merge runs the same checks: ruff, the full test suite, the fast suite without
  `.env` (as CI runs), the offline policy eval, and the web build for UI phases.
- UI phases wait for a manual browser review before merge.
- Evidence first: measure, then decide scope (D4, D7).

## Open items

- Completeness of the take-home family without tiers: conjecture only.
- Adversarial tail over 150 ms (57b, 59); proportional fee inexact and slow (opt-in).
- Voice thresholds: tuned on injected audio and one laptop-speaker test by the user (D16); no wider device check.
- Hosted demo voice needs TURN and a Deepgram key on Render (Phase 66); until then the hosted demo is text only.
- haggling_rep reads back "no special payment tiers" after the deal is sent (policy bug).
- Sim creditor rejects a legal confirm whose count differs from its own plan.
