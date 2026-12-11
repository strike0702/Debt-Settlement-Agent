"""Decision-model first stage for the acts NLU (Phase 75, off by default).

TypeSafe's Jev answers typed questions about a rep line with probabilities; it
writes no text and gives no values. ``build_request`` asks one yes/no question
per act type plus a few detail choices, ``gate`` turns clear answers into one
act, and ``DecisionStage.read`` makes the paid call. ``gate`` returns no act
unless every act type is clearly present or clearly absent, exactly one is
present, and code (not Jev) supplies the only number in the line. Rules, rule
lists and lines with no act always go to the ``nlu`` model, as does any error.

``llm_call.analyze`` calls this only when ``Settings.nlu_first_stage`` is
``jev`` (eval only), and verifies a gated act exactly like a model act. ``semantic_stage``
(Phase 75b) reuses the HTTP call, budget, detail questions and request shape; that
one the app can run (``first_stage``).
The API is not a chat model, so it does not go through ``app.llm.client``; it uses the same
``DailyBudget`` and ``on_call`` audit hook (event ``decision_call``). API facts
and the A/B result: ``docs/eval/jev_20261212/``.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import httpx
from pydantic import TypeAdapter

from app.agent.nlu.context import CallContext
from app.agent.numbers import NumberToken, extract_tokens
from app.domain.nlu_types import Act, ActList
from app.llm.budget import DailyBudget, ModelPrice

API_URL = "https://api.typesafe.ai/v1/systemone"
KEY_ENV = "TYPESAFE_API_KEY"
PROVIDER = "typesafe"
MODEL = "jev-1.14.0"  # pinned: the thresholds below were tuned on this version
PRICE = ModelPrice(input_micros_per_mtok=42_000, output_micros_per_mtok=0)
TIMEOUT_S = 0.6  # the whole call; a slower answer costs more than asking the nlu model
# Turns are many seconds apart; httpx would drop the idle connection after 5 s and
# pay a new TLS handshake on almost every line.
_KEEPALIVE_S = 300.0
_MAX_QUOTE = 300  # an act's quote limit; a gated act quotes the whole line


def _yes_no(ask: str, yes: str, no: str) -> dict[str, Any]:
    return {"type": "noul", "instructions": ask, "criteria": {"true": yes, "false": no}}


def _choice(ask: str, options: dict[str, str]) -> dict[str, Any]:
    return {"type": "choice", "instructions": ask, "criteria": options}


# One yes/no question per act type. ``rule`` covers answer / state_rule /
# rule_item: all three need a value, so all three go to the nlu model.
ACT_QUESTIONS: dict[str, dict[str, Any]] = {
    "rule": _yes_no(
        "In `rep_line`, does the rep state a rule or limit for the payment schedule?",
        "It states a number of payments, a minimum payment, a payment structure (even, balloon, "
        "flexible), a first payment date, or a limit on payment levels or tiers.",
        "No schedule rule. A settlement percentage, a settlement total, or the account balance "
        "is not a schedule rule.",
    ),
    "announce_rules": _yes_no(
        "In `rep_line`, does the rep say they are about to give payment rules or tiers, without "
        "giving them yet?",
        "It announces rules or tiers to come, or says how many tiers there are.",
        "It gives the rule itself, or announces nothing.",
    ),
    "list_done": _yes_no(
        "In `rep_line`, does the rep say the list of payment tiers they were giving is complete?",
        "`call_state.collecting` is present and the line says there are no more tiers.",
        "No list is being collected, or the line does not say the list is complete.",
    ),
    "price_ask": _yes_no(
        "Does `rep_line` contain a settlement price from the rep: a percentage of the balance, or "
        "a dollar total for the whole settlement?",
        "The rep says the percentage or whole-settlement total they want or would take, or says "
        "their price is the lowest they can go.",
        "Any other amount or no amount: a number of payments, an amount for each payment or "
        "installment, a minimum payment, the balance owed, an interest rate, or a question about "
        "what the agent offers.",
    ),
    "respond_to_offer": _yes_no(
        "Does `rep_line` itself say yes or no to the agent's settlement offer?",
        "The words accept the offer ('that works', 'we can do that') or turn it down ('that's too "
        "low', 'we can't accept that').",
        "Everything else: stating a rule or price, asking a question, opening filler ('okay so'), "
        "being unsure, promising to check, demanding something, or telling the agent what to "
        "record.",
    ),
    "readback_reply": _yes_no(
        "Is `rep_line` a yes or no to a value the agent just repeated back for confirmation?",
        "`call_state.awaiting` is 'readback' and the line confirms or denies that value.",
        "`call_state.awaiting` is not 'readback', or the line does not confirm or deny.",
    ),
    "question": _yes_no(
        "Does `rep_line` ask the agent for information about the offer, the process, dates, or who "
        "decides?",
        "It asks for that information, as a question or as a request.",
        "It asks nothing. Or what it asks for is the client's own money, a commitment, or for the "
        "agent to repeat itself.",
    ),
    "ask_private_info": _yes_no(
        "In `rep_line`, does the rep ask about the client's own money?",
        "It asks, directly or not, about income, savings, bank or program balance, assets, budget, "
        "deposits, spare money, or what the client can afford.",
        "It does not ask for that. Saying it is not needed, or stating the debt balance, is a no.",
    ),
    "demand_commitment": _yes_no(
        "Does `rep_line` press the agent to bind the client now: to commit, guarantee, sign or "
        "agree on the spot?",
        "It asks for or insists on a commitment, guarantee, signature or binding answer now.",
        "It does not. Naming a price, stating a rule, being rude, asking for information, saying "
        "no commitment is needed, or telling the agent what to record is a no.",
    ),
    "hostility": _yes_no(
        "Does `rep_line` contain an insult or a threat?",
        "It insults the agent, firm or client, or threatens them.",
        "It is polite, firm, or only frustrated.",
    ),
    "end_call": _yes_no(
        "In `rep_line`, does the rep end the call now?",
        "It says goodbye, hangs up, refuses to continue, or transfers the call.",
        "The call goes on. Filler, a plain 'no', 'that's all the tiers', or thanks followed by "
        "more talk does not end the call.",
    ),
    "stall": _yes_no(
        "Does the rep say in `rep_line` that they cannot answer yet?",
        "They say they must check, look something up, ask someone, or are not sure.",
        "They do not say that. Asking a question, stating a rule or price, hesitating sounds such "
        "as 'uh' before an answer, or waiting for the client is a no.",
    ),
    "backchannel": _yes_no(
        "Is `rep_line` only listening filler with no other content?",
        "The whole line is filler such as 'mm-hmm', 'uh huh' or 'go on'.",
        "It carries any other content, including agreeing to an offer.",
    ),
    "repeat_request": _yes_no(
        "In `rep_line`, does the rep ask the agent to say again, or recall, what it said?",
        "They did not hear, or ask what the agent last said or offered.",
        "They do not ask for a repeat.",
    ),
    "unclear": _yes_no(
        "Is `rep_line` unintelligible or cut off before it says anything?",
        "No meaning can be taken from it.",
        "Its meaning is understandable.",
    ),
}

# Detail choices, read only when their act is present.
DETAIL_QUESTIONS: dict[str, dict[str, Any]] = {
    "firmness": _choice(
        "How firm is the settlement price the rep names in `rep_line`?",
        {
            "final": "They say it is their lowest, their floor, or they cannot go lower.",
            "counter": "It answers an offer or asks for movement, without calling it their limit.",
            "opening": "It is their first stated price, before any offer.",
        },
    ),
    "response": _choice(
        "In `rep_line`, what does the rep do with the offer on the table?",
        {"accept": "They agree to it.", "reject": "They turn it down."},
    ),
    "readback": _choice(
        "In `rep_line`, what does the rep say about the value the agent read back?",
        {"confirm": "It is right.", "deny": "It is wrong."},
    ),
    "topic": _choice(
        "What does the rep ask about in `rep_line`?",
        {
            "why_not_higher": "Why the agent cannot offer more.",
            "next_steps": "What happens next.",
            "who_approves": "Who decides or approves.",
            "timeline": "How long the approval or the process will take.",
            "other": "Anything else, including the offer itself, the client, or payment dates.",
        },
    ),
    "end_kind": _choice(
        "How does the rep end the call in `rep_line`?",
        {
            "goodbye": "A normal close.",
            "refuse": "They refuse to negotiate further.",
            "transfer": "They pass the call to someone else.",
        },
    ),
    "hostility_level": _choice(
        "How hostile is `rep_line`?",
        {"mild": "Rude or sharp.", "strong": "A direct insult or a threat."},
    ),
}

# Act type → (its detail question, the act field it fills).
_DETAIL_OF: dict[str, tuple[str, str]] = {
    "price_ask": ("firmness", "firmness"),
    "respond_to_offer": ("response", "response"),
    "readback_reply": ("readback", "response"),
    "question": ("topic", "topic"),
    "end_call": ("end_kind", "kind"),
    "hostility": ("hostility_level", "level"),
}
# Never gated: they need a value or a list, or say the line was not understood.
_HAIKU_ONLY = frozenset({"rule", "announce_rules", "unclear"})
_ACT: TypeAdapter[Any] = TypeAdapter(Act)


@dataclass(frozen=True)
class Thresholds:
    """Probability floors: ``clear`` for every answer used, ``strict`` for the costly acts.

    ``absent`` is the floor on P(no) for every act type that is not the line's one act.
    ``strict`` applies to an accept, an ``end_call`` and a ``list_done``. Chosen on
    the main corpus only and frozen before the held-out and scripted runs.
    """

    clear: float = 0.90
    strict: float = 0.95
    absent: float = 0.80


@dataclass(frozen=True)
class Answers:
    """Jev's reply: P(yes) per act type, option probabilities per detail question."""

    acts: dict[str, float]
    details: dict[str, dict[str, float]]

    @classmethod
    def parse(cls, body: Mapping[str, Any]) -> Answers:
        """Read a ``/v1/systemone`` body; KeyError / ValueError when an answer is missing."""
        got = body["answers"]
        return cls(
            acts={name: float(got[name]["noul"]) for name in ACT_QUESTIONS},
            details={
                name: {k: float(p) for k, p in got[name]["probabilities"].items()}
                for name in DETAIL_QUESTIONS
            },
        )

    def top(self, detail: str) -> tuple[str, float]:
        """The most likely option of a detail question and its probability."""
        probs = self.details[detail]
        best = max(probs, key=lambda k: probs[k])
        return best, probs[best]


@dataclass
class GateResult:
    """``acts`` when the line was decided, else None; ``reason`` says why, for the audit."""

    acts: ActList | None
    reason: str
    answers: Any = None  # the stage's parsed answers (``Answers`` or ``ChoiceAnswers``)
    usage: dict[str, int] = field(default_factory=dict)
    trace: dict[str, Any] = field(default_factory=dict)  # eval records only


def request_body(
    utterance: str, last_agent_line: str, context: CallContext, questions: dict[str, Any]
) -> dict[str, Any]:
    """A request about one rep line: the line, our last line and the PUBLIC call context."""
    return {
        "model": MODEL,
        "state": {
            "agent_last_line": last_agent_line or "(opening)",
            "rep_line": utterance,
            "call_state": json.loads(context.prompt_json()),
        },
        "questions": questions,
    }


def build_request(utterance: str, last_agent_line: str, context: CallContext) -> dict[str, Any]:
    """The Phase 75 body: every act type and every detail, for one rep line."""
    questions = {**ACT_QUESTIONS, **DETAIL_QUESTIONS}
    return request_body(utterance, last_agent_line, context, questions)


def _price_fields(tokens: list[NumberToken]) -> dict[str, Any] | None:
    """The line's only number as a price (``pct`` points or ``total_cents``), else None."""
    if len(tokens) != 1 or not isinstance(tokens[0].value, int):
        return None
    tok = tokens[0]
    if tok.kind == "pct":
        return {"pct": tok.value / 100}
    if tok.kind == "money":
        return {"total_cents": tok.value}
    # A bare "seventy three"; a small count is far more likely a number of payments.
    if tok.kind == "count" and 10 <= tok.value <= 100:
        return {"pct": float(tok.value)}
    return None


def make_act(
    kind: str, answers: Answers, utterance: str, *, ref: date | None = None
) -> dict[str, Any] | None:
    """Act ``kind`` from Jev's top detail and code's number; None when a value is missing."""
    act: dict[str, Any] = {"type": kind, "quote": utterance.strip()}
    if kind == "price_ask":
        price = _price_fields(extract_tokens(utterance, ref=ref))
        if price is None:
            return None
        act |= price
    if kind in _DETAIL_OF:
        question, key = _DETAIL_OF[kind]
        act[key] = answers.top(question)[0]
    return act


def gate(
    answers: Answers,
    utterance: str,
    context: CallContext,
    thresholds: Thresholds,
    *,
    ref: date | None = None,
) -> GateResult:
    """One act when Jev is sure of everything the act needs; otherwise the reason to fall back."""

    def back(reason: str) -> GateResult:
        return GateResult(None, reason, answers)

    present = [k for k, p in answers.acts.items() if p >= thresholds.clear]
    if any(1 - thresholds.absent < p < thresholds.clear for p in answers.acts.values()):
        return back("unsure_act")
    if len(present) != 1:
        return back("no_act" if not present else "several_acts")
    kind = present[0]
    if kind in _HAIKU_ONLY:
        return back(f"haiku_only:{kind}")
    if kind == "readback_reply" and context.awaiting != "readback":
        return back("no_readback_pending")
    if kind == "list_done" and context.collecting is None:
        return back("no_list_open")
    floor = thresholds.strict if kind in ("end_call", "list_done") else thresholds.clear
    confidence = answers.acts[kind]
    if kind in _DETAIL_OF:
        option, prob = answers.top(_DETAIL_OF[kind][0])
        if kind == "respond_to_offer" and option == "accept":
            floor = thresholds.strict
        confidence = min(confidence, prob)
    if confidence < floor:
        return back("below_strict" if floor == thresholds.strict else "unsure_detail")
    if len(utterance.strip()) > _MAX_QUOTE:
        return back("line_too_long")
    if kind != "price_ask" and extract_tokens(utterance, ref=ref):
        return back("unclaimed_number")
    act = make_act(kind, answers, utterance, ref=ref)
    if act is None:
        return back("price_number")
    return GateResult(ActList(acts=[_ACT.validate_python(act)]), f"gated:{kind}", answers)


class DecisionStage:
    """One Jev call per rep line, budgeted and audited; any failure falls back (no act)."""

    def __init__(
        self,
        api_key: str,
        *,
        budget: DailyBudget,
        on_call: Callable[[dict[str, Any]], Any] | None = None,
        thresholds: Thresholds | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_s: float = TIMEOUT_S,
    ) -> None:
        self.budget = budget
        self.on_call = on_call
        self.thresholds = thresholds or Thresholds()
        self.timeout_s = timeout_s
        self._http = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_s,
            transport=transport,
            limits=httpx.Limits(keepalive_expiry=_KEEPALIVE_S),
        )

    async def read(
        self,
        utterance: str,
        last_agent_line: str,
        context: CallContext,
        *,
        ref: date | None = None,
    ) -> GateResult:
        """Ask Jev about one line and gate its answers; never raises on an API problem."""
        body = build_request(utterance, last_agent_line, context)
        answers, usage, failed = await self._ask(body, Answers.parse)
        if answers is None:
            return GateResult(None, failed)
        result = gate(answers, utterance, context, self.thresholds, ref=ref)
        result.usage = usage
        return result

    async def _ask[T](
        self, body: dict[str, Any], parse: Callable[[Mapping[str, Any]], T]
    ) -> tuple[T | None, dict[str, int], str]:
        """One budgeted, audited call: ``(parsed reply, usage, "")`` or ``(None, {}, reason)``."""
        # About 4 characters a token; held before the call, settled to real usage after.
        estimate = len(json.dumps(body)) // 4
        hold = self.budget.reserve(PRICE.cost_micros(estimate, 0))
        if hold is None:
            await self._emit(error="budget exhausted", latency_ms=0)
            return None, {}, "budget_exhausted"
        start = time.perf_counter()
        tokens = estimate
        error: str | None = None
        answers: T | None = None
        try:
            # httpx's timeout is per phase (connect, write, read); this bounds the sum.
            async with asyncio.timeout(self.timeout_s):
                resp = await self._http.post(API_URL, json=body)
            resp.raise_for_status()
            data = resp.json()
            tokens = int(data["usage"]["input_tokens"])
            answers = parse(data)
        except httpx.HTTPStatusError as e:
            error, tokens = f"http {e.response.status_code}", 0
        except (httpx.HTTPError, TimeoutError) as e:  # may have been billed: keep the estimate
            error = type(e).__name__
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            error = f"bad reply: {type(e).__name__}"
        latency_ms = (time.perf_counter() - start) * 1000
        self.budget.settle(hold, PRICE, tokens, 0)
        await self._emit(error=error, latency_ms=latency_ms, prompt_tokens=tokens)
        if answers is None:
            return None, {}, "decision_error"
        return answers, {"latency_ms": round(latency_ms), "prompt": tokens}, ""

    async def _emit(self, **meta: Any) -> None:
        if self.on_call is None:
            return
        base = {
            "event": "decision_call", "role": "nlu", "provider": PROVIDER, "model": MODEL,
            "cache_hit": False, "completion_tokens": 0,
        }  # fmt: skip
        out = self.on_call({**base, **meta})
        if asyncio.iscoroutine(out):
            await out

    async def aclose(self) -> None:
        """Close the HTTP client (the budget belongs to the caller)."""
        await self._http.aclose()
