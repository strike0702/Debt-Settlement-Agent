# TypeSafe Jev: what the official docs say (read 2026-12-12)

Sources (TypeSafe's own domain and its PyPI package only):

- Index: https://docs.typesafe.ai/llms.txt; OpenAPI: https://api.typesafe.ai/openapi.json
- Endpoint: https://docs.typesafe.ai/api/system-one.md; errors and limits: https://docs.typesafe.ai/api/errors.md
- Models and price: https://docs.typesafe.ai/models.md; state: https://docs.typesafe.ai/concepts/state.md
- Question types: https://docs.typesafe.ai/primitives.md, `/primitives/choice.md`, `/primitives/noul.md`
- Patterns: https://docs.typesafe.ai/patterns/fan-out.md, `/patterns/companion-noul.md`, `/confidence.md`
- Known weaknesses: https://docs.typesafe.ai/model-jaggedness.md; data handling: https://docs.typesafe.ai/legal.md
- SDK: https://pypi.org/project/typesafe-sdk/ (0.7.6)

| Topic | Answer |
|---|---|
| Auth | `Authorization: Bearer <TYPESAFE_API_KEY>`. The key was accepted (200 on `GET /v1/models`). |
| Endpoint | `POST https://api.typesafe.ai/v1/systemone` with `model`, `state`, `questions`. |
| Model | `jev-1.14.0`, pinned: the docs say to pin the version when thresholds are tuned, because `jev-latest` moves. |
| Bool question | `{"type": "noul", "instructions", "criteria": {"true", "false"}}` → `noul`, the probability of yes. |
| Choice question | `{"type": "choice", "instructions", "criteria": {option: description}}` → `choice`, `probabilities` per option, `confidence`. |
| Multi-label | No multi-select type. Ask several Nouls in one request; each is answered independently, in parallel. |
| "None of these" | A Choice always picks an option, even when none applies. The docs' fix is a Noul that asks whether any fits. |
| Extra context | Yes: `state` may be a string, object or array. We send the line, the agent's last line and the PUBLIC call context. |
| Limits | 64k tokens per request, 32k per question (state plus that question); 32 MiB body; organization rate limits (429), 529 when overloaded. |
| Price | $0.042 per million input tokens; output is free. |
| Data | Not trained on customer requests. Zero retention only for enterprise. Our data is synthetic. |
| Warned about | Literal reading, numbers and counting, double negatives, long state, adversarial text, option order. |

## Choices made from this

- **One Noul per act type, not one Choice for the primary act.** A line can hold several acts, and the
  gate must see both "only one act" and "no act at all". A Choice cannot say either.
- **Choice for details** (firmness, accept / reject, confirm / deny, topic, how the call ends). They are
  sent with every line, as the docs advise, and read only when their act is present.
- **Plain httpx, no SDK.** It is one JSON POST and httpx is already a dependency.
- **Numbers stay in code.** Jev never supplies a value.
