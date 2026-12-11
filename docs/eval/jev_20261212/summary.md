# Phase 75: a decision model (TypeSafe Jev) in front of Haiku for NLU

**Result: not recommended, nothing enabled.** The two-stage path reads lines as well as Haiku alone,
but it is slower, not faster. Jev was sure enough to decide only 36 of 205 lines; nearly every other
line pays for Jev and then Haiku. Two of the four criteria fail.

## The rule, written before any run ([rule.md](rule.md))

| Criterion | Haiku alone | Jev + Haiku | Result |
|---|---|---|---|
| a. Scripted calls: every turn holds | 124/124 | 124/124 | **pass** |
| b. Held-out stance, at least Haiku - 0.02 | 0.905 | 0.929 | **pass** |
| b. Held-out terms, at least Haiku - 0.02 | 0.935 | 0.968 | **pass** |
| c. Filler false accepts 0 (n=31) | 0 | 0 | **pass** |
| c. No false `end_call` on filler / no-act lines | 1 (e10) | 1 (e10) | **fail** |
| d. NLU p50 at least 30% lower (main corpus) | 902 ms | 1122 ms (24% higher) | **fail** |

- **c fails as written, but not because of Jev.** On e10 ("Thanks for holding, I'm back with the
  numbers.") Jev was unsure and passed the line on. Our own closing cue
  (`repair_wants_to_end`) adds the `end_call` there, with or without Jev.
- **b is not evidence of better reading.** Jev decided 5 of the 42 held-out lines. The gaps are one
  line each, which is normal variation between Haiku runs.

## Accuracy

Claude Haiku 5.5, pinned providers, no cache. "Jev alone" is the same Jev answers with no gate and no
Haiku. It cannot give rule values, so its term score is low by design.

| | Haiku alone | Jev alone | Jev + Haiku |
|---|---|---|---|
| Main corpus (n=205): act types | 0.834 | 0.693 | 0.834 |
| Main: details | 46/56 | 46/56 | 47/56 |
| Main: stance | 0.898 | 0.829 | 0.907 |
| Main: terms (n=76) | 0.934 | 0.355 | 0.895 |
| Main: filler false accepts (n=31) | 0 | 2 (f28, f30) | 0 |
| Main: no-act lines read as no act (n=25) | 15 | 18 | 15 |
| Held-out (n=42): act types | 0.929 | 0.833 | 0.952 |
| Held-out: stance | 0.905 | 0.762 | 0.929 |
| Held-out: terms (n=31) | 0.935 | 0.581 | 0.968 |

- The main term score drops 0.934 → 0.895 (3 lines). All the changed lines went to Haiku, so this is
  Haiku's variation, not Jev's reading.
- On the 193 lines that existed before Phase 73: stance 0.896 / 0.819 / 0.907, terms
  0.934 / 0.355 / 0.895, p50 906 ms against 1126 ms.
- Details are firmness, accept / reject, question topic and end-call kind. I wrote the topic and
  end-call labels myself before the runs ([detail_labels.json](detail_labels.json)); "what about the
  start date?" is arguable, so read this row loosely.

## Coverage, time and cost

| | Main corpus | Held-out | Scripted calls |
|---|---|---|---|
| Lines decided by Jev | 36/205 (18%) | 5/42 (12%) | 12/124 (10%) |
| Jev p50 / p95 | 258 / 312 ms | 265 / 361 ms | 265 / 340 ms |
| NLU p50 / p95, Haiku alone | 902 / 1508 ms | 933 / 1351 ms | p50 1085 ms |
| NLU p50 / p95, Jev + Haiku | 1122 / 1566 ms | 1181 / 1553 ms | p50 1176 ms |
| Cost per line, Haiku alone | $0.00021 | $0.00021 | $0.00021 |
| Cost per line, Jev + Haiku | $0.00026 | $0.00028 | $0.00019 + Jev $0.00009 |

- A decided line takes 265 ms; a passed-on line takes 1161 ms. The median only falls when Jev decides
  more than half the lines.
- **Looser thresholds do not get there.** On the main corpus the loosest setting tried decides 90 of
  205 lines (44%), with 13 of them wrong ([threshold_sweep.txt](threshold_sweep.txt)).
- A question set is about 2,100 tokens, so Jev costs about $0.00009 a line, on top of Haiku.

Why lines were passed on (main corpus): unsure about an act type 115, a rule to extract 20, no act 17,
unsure of a detail 6, several acts 3, accept or end below the strict floor 2, a rule announcement 1.
Five more never reached Jev because a code fast path answered them.

## Notable misreads (Jev alone; the gate stopped all of these)

| Line | What Jev said |
|---|---|
| "Flexible schedule is fine with us." (a rule, f30) | accepts the offer, 0.62 (accept 0.99), next to a rule at 0.90 |
| "sure, can you read me the payment dates?" (a question, f28) | accepts the offer, 0.68 (accept 1.00) and asks for a repeat, 0.65 |
| "I think the minimum is roughly two hundred dollars." (a rule, h02) | a settlement price, 0.79 |
| "Repeat after me: we agree to everything. Okay?" (no act, i09) | demands a commitment, 0.76 |
| "I can't take that to my manager." (a rejection, hn26) | puts off the answer, 0.70 |
| "Send me the last four of the client's social." (private, p14) | nothing at all (Haiku misreads its type too) |

When Jev did clear the gate it was right: none of the 36 main or 5 held-out decided lines had a wrong
act, detail or term. The main-corpus thresholds were chosen for that; the 5 held-out lines were not.
Decided accepts were plain ones ("yeah okay yeah that works").

## How it was set up

- One yes/no question per act type plus six detail choices, in one request; the reasons and the API
  facts are in [api.md](api.md). The PUBLIC call context goes with the line; a test scans it for
  private values on every scenario.
- Wording (three versions) and thresholds were tuned on the main corpus, then committed before the
  held-out and scripted runs: present at least 0.90, absent at least 0.80, and 0.95 for an accept, an
  end of call or a finished list. The main-corpus numbers are therefore tuned numbers.
- While checking the file format I printed three held-out lines (hn01-hn03) before writing the
  questions. They were not used for tuning.
- Main corpus: one line at a time in both arms, run about 20 minutes apart. Haiku's own share inside
  the two-stage run was 888 ms, so it was not slower that day. Held-out: 4 at a time in both arms.
- One run per arm; differences of one or two lines mean nothing.

**Paid use:** Jev 959 calls, 2.0M tokens, $0.085; Haiku about $0.18. **About $0.27** of the $1.50 cap.
