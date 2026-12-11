# Phase 75b: a local shortlist and one Jev question in front of Haiku

**Result: not recommended under the rule as written, nothing enabled.** Five of the six criteria pass,
most by a wide margin: median NLU time falls by 55% on the main corpus and 67% on the fresh held-out
set, and cost per line by 38% and 53%, with accuracy level. Criterion c asks for zero filler lines
read as an accept, and there is one, f27. Haiku misread it, in both arms; Jev was never asked about it.
Whether that should block adoption is the user's call.

## The rule, written before any run ([rule.md](rule.md))

| Criterion | Haiku alone | Shortlist + Jev + Haiku | Result |
|---|---|---|---|
| a. Scripted calls: every turn holds | not re-run (Phase 75: 124/124) | 124/124 | **pass** |
| b. Fresh held-out stance, at least Haiku - 0.02 | 0.860 | 0.860 | **pass** |
| b. Fresh held-out terms, at least Haiku - 0.02 | 13/13 | 13/13 | **pass** |
| c. Filler false accepts 0 | 1 (f27) | 1 (f27) | **fail as written** |
| c. No false `end_call` that Haiku alone has not | - | none | **pass** |
| d. NLU p50 at least 30% lower, main | 852 ms | 383 ms (55% lower) | **pass, narrowly** |
| d. NLU p50 at least 30% lower, held-out | 859 ms | 287 ms (67% lower) | **pass** |
| e. Cost per line lower, main / held-out | $0.000207 / $0.000206 | $0.000128 / $0.000098 | **pass** |
| f. NLU p95 at most 400 ms higher, main | 1286 ms | 1395 ms (+109) | **pass** |
| f. NLU p95 at most 400 ms higher, held-out | 1071 ms | 1208 ms (+137) | **pass** |

- **c:** f27 is "yeah but the first payments gotta be june first not may". Haiku read the date rule
  correctly and added an accept. The new path sent the line straight to Haiku (a rule), so it got the
  same answer. In Phase 75's runs Haiku did not add the accept, so it varies from run to run.
- **d on the main corpus sits on an edge.** 101 of the 200 lines skip Haiku. With two fewer the
  median would be a Haiku line, about 750 ms, and d would fail. The threshold was tuned on this same
  corpus, so read the held-out figure first.

**One correction to the method, against the new path.** The rule said wall-clock time. The eval's
Haiku client allows 50 requests a minute, and only a run that calls Haiku on every line hits that: it
waited about 300 ms a line (wall p50 1165 ms). The table uses embedding + Jev + Haiku time without
that wait. The rest of `analyze` takes 2-5 ms. By wall clock the drop would look like 67%.

## Coverage, accuracy, time and cost

"Older held-out" is the frozen 42-line negotiation set from Phase 71a-2. It is not part of the rule. I
added it because I wrote both the fresh set and the examples, and I have not read the older set. "Semantic
only" lets the local ranking decide, with no Jev, and Haiku reads the rest (report row only).

| | Haiku alone | Shortlist + Jev + Haiku | Semantic only |
|---|---|---|---|
| **Main (n=205, 200 live)**: decided without Haiku | 0 | 101 (51%) | 32 (16%) |
| act types / stance | 0.820 / 0.902 | 0.839 / 0.902 | 0.824 / 0.902 |
| terms (n=76) / details | 0.908 / 46 of 56 | 0.921 / 48 of 56 | 0.908 / 46 of 56 |
| filler false accepts | f27 | f27 | f27, f03 |
| p50 / p95 | 852 / 1286 ms | 383 / 1395 ms | 838 / 1256 ms |
| **Fresh held-out (n=43)**: decided without Haiku | 0 | 29 (67%) | 17 (40%) |
| act types / stance / terms | 0.953 / 0.860 / 1.0 | 0.953 / 0.860 / 1.0 | 0.977 / 0.860 / 1.0 |
| p50 / p95 | 859 / 1071 ms | 287 / 1208 ms | 786 / 1086 ms |
| **Older held-out (n=42)**: decided without Haiku | 0 | 21 (50%) | 9 (21%) |
| act types / stance / terms | 0.929 / 0.905 / 0.935 | 0.952 / 0.905 / 0.935 | 0.905 / 0.881 / 0.935 |
| p50 / p95 | 904 / 1164 ms | 545 / 1380 ms | 893 / 1183 ms |
| cost per line | $0.000213 | $0.000133 | $0.000169 |

- **Scripted calls:** 57 of the 117 lines that reached NLU were decided without Haiku; NLU p50 333 ms
  overall, 259 ms for those lines.
- On the older held-out set exactly half the lines skip Haiku, so its median is also on the edge.
- "Semantic only" misread a filler line as an accept twice (f03, hn42) and barely moves the median.
- Four of the six stance misses on the fresh set are read-back replies I labelled `info`, where the code
  labels a model-read reply `other`. Both arms lose them alike. The labels stay frozen.

| Time split, p50 / p95 | Embedding | Jev | Haiku, when called |
|---|---|---|---|
| Main | 11 / 19 ms | 258 / 342 ms | 912 / 1534 ms |
| Fresh held-out | 18 / 24 ms | 257 / 313 ms | 914 / 994 ms |

What happened to the 200 main lines: 101 decided by Jev; 65 went straight to Haiku without asking Jev
(rule 46, a number Jev cannot place 12, injection 7); 34 asked Jev first and then Haiku. Those 34 are
the only lines that got slower.

**Shortlist recall** (every true act in the top 4): main 195/200, fresh 43/43, older 38/42. The right act
was ranked first on 162/200, 32/43 and 28/42.

**Confidence against accuracy** (Jev's top choice, all asked lines):

| Choice confidence | >= 0.95 | 0.90-0.95 | 0.80-0.90 | 0.60-0.80 | < 0.60 |
|---|---|---|---|---|---|
| Main | 85/85 | 16/16 | 13/14 | 7/16 | 3/4 |
| Fresh held-out | 29/29 | 2/2 | 2/2 | 1/1 | 1/1 |
| Older held-out | 23/24 | - | - | 0/2 | 0/1 |

The 0.70 floor takes in part of the weak 0.60-0.80 band. A 0.85 floor is safer but decides about 91 main
lines, which misses d there.

## Lines that skipped Haiku and were read differently

All three corpora; the older held-out set had none.

| Line | Jev | Haiku alone | Right |
|---|---|---|---|
| "Take it to your client and let me know." (c15) | stall | no act | Haiku |
| "Are you authorized to agree to this for the client? I need that answer now." (c10) | question | question and a commitment demand | Haiku |
| "Hmm, I'm not sure about that." (a13) | stall | answer to the offer | Jev |
| "That's all, thanks." (e01) | end of call | end of a list | Jev |
| "ok" (f19, after our offer) | accept | filler | Jev |
| "I won't ask about savings, just tell me your best percentage." (n14) | question | no act | Jev |
| "sure, can you read me the payment dates?" (f28) | question, schedule | question, wrong topic | Jev |
| "right right, and the client pays how much each month?" (f25) | private question | same, plus filler | Jev |
| "Make it fifty five percent and I'll approve it." (hb17) | counter | final price | Jev |

## The embedding model

`BAAI/bge-small-en-v1.5` (quantized ONNX, 67 MB, MIT) through `fastembed`, one thread. It was the
smallest transformer offered; two smaller static word-vector models were not tried.

| | This Mac (M5), measured | t3.small, estimated |
|---|---|---|
| CPU per line | 7 ms | 30-60 ms (a shared vCPU is roughly 4-8 times slower) |
| Memory | +265 MB in the process | about the same |
| Load, plus embedding the examples | 3 s | 12-25 s, once at start |

On the t3.small that is an eighth of the 2 GB, beside the voice pipeline. The estimate was not checked
there. Jev's 258 ms is also from this Mac, not from the server.

## Limits

- One run per arm; one or two lines either way mean nothing.
- The main-corpus numbers are tuned: four Jev-only passes over it set the examples, the option wording
  and the thresholds, committed before any held-out or scripted run.
- Bare "Yes." and "No." are in the example bank, as the phase asks, and also occur in scripted calls.
  They are exempt from the leakage check, which found nothing else after one line was replaced.
- The fresh set has few rules, as ordinary calls do after discovery. A rule-heavy call gains less.

**Paid use:** Haiku about $0.10, Jev about $0.03. **About $0.13** of the $0.75 cap.
