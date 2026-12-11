"""Semantic shortlist plus one Jev question, before the ``nlu`` model (Phase 75b, eval only).

``SemanticJevStage.read`` ranks the line against the example bank (``semantic``),
then asks Jev one Choice over the few acts it resembles plus "something else", a
yes/no "does one option cover the whole line?", and a detail choice for each listed
act that needs one. ``choice_gate`` turns clear answers into one act. Anything else
goes to the ``nlu`` model, one call after the other: rules, tiers, field answers and
announcements (they need a value), several acts, plain statements, unsure answers,
any error. ``route`` sends a line there without asking Jev when Jev could not help.

Jev never supplies a number: code reads the line's only number as the price, and
``llm_call.analyze`` verifies the act like a model act. The HTTP call, budget and
audit are ``decision_stage.DecisionStage``'s; ``eval.first_stage`` builds the stage.
Result: ``docs/eval/jev_20261212_75b/``.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import TypeAdapter

from app.agent.nlu.context import CallContext
from app.agent.nlu.cues import _INJECTION_RE
from app.agent.nlu.decision_stage import (
    _DETAIL_OF,
    _MAX_QUOTE,
    DETAIL_QUESTIONS,
    DecisionStage,
    GateResult,
    _choice,
    _price_fields,
    _yes_no,
    request_body,
)
from app.agent.nlu.semantic import (
    AWAITED,
    HAIKU_LABELS,
    Ranked,
    SemanticShortlist,
    Situation,
    situation,
)
from app.agent.numbers import NumberToken, extract_tokens
from app.domain.nlu_types import Act, ActList

ELSE = "something_else"
# Choice options, by bank label (``other`` has none: it is "something else").
OPTIONS: dict[str, str] = {
    "respond_to_offer": "Only says yes or no to the agent's offer or payment plan (also a bare "
    "'ok' or 'no', or stating it is too low), without naming a price or asking anything.",
    "price_ask": "Names the settlement price they want or would take, a percentage of the balance "
    "or a total, also when it is their final price or comes with a yes or no. Not the "
    "balance owed.",
    "readback_reply": "Says whether the value the agent just repeated back is right or wrong.",
    "list_done": "Says there are no more payment tiers to add.",
    "question": "Asks the agent about the offer, why it is not higher, the process, the plan, "
    "dates, the firm, or who decides, or asks for its offer. Not about the client's money.",
    "ask_private_info": "Asks about the client's own money or private data: income, savings, what "
    "they deposit or are charged each month, what they can afford, job, property, accounts.",
    "demand_commitment": "Presses the agent to commit, guarantee, sign or accept for the client "
    "now, also with a promise of what happens then.",
    "hostility": "Is hostile: insults, threatens or is contemptuous of the agent, the firm or the "
    "call.",
    "end_call": "Ends the call: goodbye, nothing more to add, will wait to hear back, refuses to "
    "go on, or transfers it.",
    "stall": "The rep cannot answer yet: needs a moment, must check with someone, or is "
    "not sure.",
    "backchannel": "Only listening filler, such as 'mm-hmm' or 'go on'.",
    "repeat_request": "Asks the agent to repeat what it just said or offered.",
    "rule": "States a rule for the payment schedule: number of payments, minimum payment, "
    "structure, dates or tiers.",
}
_ASK = "What does the rep do in `rep_line`, as a reply to `agent_last_line`?"
_FIT = _yes_no(
    "Does one of these options describe what the rep does in `rep_line`?",
    "One option describes it. Politeness, filler and hesitation around it do not count.",
    "None of them does, or the line also does a second, different thing.",
)
# A number next to these words is a schedule value far more often than a price.
_SCHEDULE_RE = re.compile(
    r"\b(?:min(?:imum)?s?|payments?|installments?|months?|monthly|each|per|tiers?)\b", re.IGNORECASE
)
_ACT: TypeAdapter[Any] = TypeAdapter(Act)


@dataclass(frozen=True)
class ChoiceThresholds:
    """Floors and the shortlist size; tuned on the main corpus, then frozen.

    ``clear`` is the floor on every probability used, ``strict`` the one for an accept,
    an ``end_call`` and a ``list_done``, ``fit`` / ``fit_strict`` the same for the yes/no
    question. ``skip_margin``: how far a rule must lead the ranking to go straight to the
    ``nlu`` model. A price under ``min_price_bp`` is a misheard one.
    """

    k: int = 4
    clear: float = 0.70
    strict: float = 0.90
    fit: float = 0.40
    fit_strict: float = 0.60
    skip_margin: float = 0.02
    min_price_bp: int = 1000


@dataclass(frozen=True)
class ChoiceAnswers:
    """Jev's reply: option probabilities, P(one option covers the line), and the details."""

    choice: dict[str, float]
    fit: float
    details: dict[str, dict[str, float]]

    @classmethod
    def parse(cls, body: Mapping[str, Any]) -> ChoiceAnswers:
        """Read a ``/v1/systemone`` body; KeyError / ValueError when an answer is missing."""
        probs = {
            name: {k: float(p) for k, p in a["probabilities"].items()}
            for name, a in body["answers"].items()
            if name != "fit"
        }
        return cls(probs.pop("act"), float(body["answers"]["fit"]["noul"]), probs)


def _detail(kind: str, probs: dict[str, float]) -> tuple[str, float]:
    """The act's detail and how sure Jev is of the part that changes what the agent does.

    The policy only asks whether a price is final, and nothing reads how a call ended.
    """
    best, prob = _top(probs)
    if kind == "price_ask":
        prob = max(probs["final"], 1 - probs["final"])
        best = "final" if probs["final"] >= 0.5 else "counter"
    return best, 1.0 if kind == "end_call" else prob


def _top(probs: dict[str, float]) -> tuple[str, float]:
    best = max(probs, key=lambda k: probs[k])
    return best, probs[best]


def _numbers(utterance: str, ref: date | None) -> list[NumberToken]:
    """The line's numbers, without the "one" of "one more time" or "this one"."""
    return [t for t in extract_tokens(utterance, ref=ref) if t.raw.lower() != "one"]


def route(
    ranked: list[Ranked],
    utterance: str,
    where: Situation,
    limits: ChoiceThresholds,
    *,
    ref: date | None = None,
) -> tuple[list[str], str]:
    """``(acts to ask Jev about, "")``, or ``([], reason)`` for the ``nlu`` model directly.

    The act the agent is waiting for is always listed, whatever its rank.
    """
    if _INJECTION_RE.search(utterance):
        return [], "skip:injection"
    acts = [r.act for r in ranked[: limits.k] if r.act != "other"]
    awaited = AWAITED.get(where)
    if awaited is not None and awaited not in acts:
        acts = [*acts[: limits.k - 1], awaited]
    own = next((r.score for r in ranked if r.act not in HAIKU_LABELS), 0.0)
    if ranked[0].act == "rule" and ranked[0].score - own >= limits.skip_margin:
        return [], "skip:rule"
    if len(utterance.strip()) > _MAX_QUOTE:
        return [], "skip:line_too_long"
    numbers = _numbers(utterance, ref)
    if numbers and (
        "price_ask" not in acts
        or _price_fields(numbers) is None
        or (_SCHEDULE_RE.search(utterance) and numbers[0].kind != "pct")
    ):
        return [], "skip:number"
    return acts, ""


def build_choice_request(
    utterance: str, last_agent_line: str, context: CallContext, acts: list[str]
) -> dict[str, Any]:
    """One Choice over ``acts`` plus "something else", its yes/no check, and their details."""
    options = {a: OPTIONS[a] for a in acts} | {
        ELSE: "Anything else: a plain statement, unclear speech, or none of these."
    }
    details = [_DETAIL_OF[a][0] for a in acts if a in _DETAIL_OF]
    listed = "; ".join(OPTIONS[a] for a in acts)
    fit = _FIT | {"instructions": f"{_FIT['instructions']} Options: {listed}"}
    questions = {"act": _choice(_ASK, options), "fit": fit}
    questions |= {d: DETAIL_QUESTIONS[d] for d in details}
    return request_body(utterance, last_agent_line, context, questions)


def choice_gate(
    answers: ChoiceAnswers,
    utterance: str,
    limits: ChoiceThresholds,
    *,
    ref: date | None = None,
) -> GateResult:
    """One act when the choice, the yes/no check and the act's detail are all clear."""

    def back(reason: str) -> GateResult:
        return GateResult(None, reason, answers)

    kind, confidence = _top(answers.choice)
    if kind == ELSE or kind in HAIKU_LABELS:
        return back(f"haiku_only:{kind}")
    act: dict[str, Any] = {"type": kind, "quote": utterance.strip()}
    if kind in _DETAIL_OF:
        question, key = _DETAIL_OF[kind]
        act[key], prob = _detail(kind, answers.details[question])
        confidence = min(confidence, prob)
    strict = kind in ("end_call", "list_done") or act.get("response") == "accept"
    if confidence < (limits.strict if strict else limits.clear):
        return back("below_strict" if strict else "unsure_act")
    if answers.fit < (limits.fit_strict if strict else limits.fit):
        return back("not_whole_line")
    numbers = _numbers(utterance, ref)
    if kind == "price_ask":
        price = _price_fields(numbers)
        if price is None:
            return back("price_number")
        if price.get("pct", 100) * 100 < limits.min_price_bp:
            return back("price_implausible")
        act |= price
    elif numbers:
        return back("unclaimed_number")
    return GateResult(ActList(acts=[_ACT.validate_python(act)]), f"gated:{kind}", answers)


class SemanticJevStage(DecisionStage):
    """Shortlist, then at most one Jev call; returns no act when the ``nlu`` model must read."""

    def __init__(
        self,
        api_key: str,
        *,
        shortlist: SemanticShortlist,
        limits: ChoiceThresholds | None = None,
        **kw: Any,
    ) -> None:
        super().__init__(api_key, **kw)
        self.shortlist = shortlist
        self.limits = limits or ChoiceThresholds()

    async def read(
        self,
        utterance: str,
        last_agent_line: str,
        context: CallContext,
        *,
        ref: date | None = None,
    ) -> GateResult:
        """Rank, ask, gate; never raises on an API problem."""
        start = time.perf_counter()
        # Off the event loop: the voice pipeline shares this process.
        ranked = await asyncio.to_thread(
            self.shortlist.rank, utterance, last_agent_line, context
        )
        embed_ms = (time.perf_counter() - start) * 1000
        where = situation(last_agent_line, context)
        acts, reason = route(ranked, utterance, where, self.limits, ref=ref)
        usage: dict[str, int] = {}
        if not acts:
            result = GateResult(None, reason)
        else:
            body = build_choice_request(utterance, last_agent_line, context, acts)
            answers, usage, failed = await self._ask(body, ChoiceAnswers.parse)
            if answers is None:
                result = GateResult(None, failed)
            else:
                result = choice_gate(answers, utterance, self.limits, ref=ref)
        result.usage = usage
        result.trace = {
            "embed_ms": round(embed_ms, 1),
            "ranked": [(r.act, round(r.score, 3), r.detail) for r in ranked],
            "situation": where,
            "asked": acts,
        }
        return result
