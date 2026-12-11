"""Decision-model first stage (Phase 75): gate rules, fallback, and what is sent.

- A fake Jev reply (the documented response shape) is gated into one act only
  when every answer is clear; accept / end_call / list_done need the stricter
  floor; rules, several acts, no act and unclaimed numbers fall back.
- The request never carries a PRIVATE value on any scenario's autoplay.
- Off by default; on, a gated line skips the ``nlu`` model and any API problem
  or a spent budget falls back to it.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
import pytest

import app.agent.orchestrator as orch_mod
from app.agent.nlu import CallContext, analyze, build_call_context
from app.agent.nlu.decision_stage import (
    ACT_QUESTIONS,
    API_URL,
    DETAIL_QUESTIONS,
    Answers,
    DecisionStage,
    Thresholds,
    build_request,
    gate,
)
from app.agent.nlu.semantic_stage import OPTIONS, build_choice_request
from app.agent.numbers import extract_tokens
from app.autoplay import new_autoplay_call, run_autoplay
from app.config import Settings
from app.domain.negotiation import accept_line_bp
from app.domain.scenario import load_scenario, resolve_scenario_dir
from app.llm.budget import DailyBudget
from tests.wsutil import offline_settings

_REF = date(2026, 4, 1)
_T = Thresholds(clear=0.9, strict=0.97, absent=0.9)
_OFFER = CallContext(phase="NEGOTIATE", awaiting="price_response", our_last_offer_pct=50.0)
_SCENARIOS = sorted(p.name for p in resolve_scenario_dir("easy_deal").parent.iterdir())


def _body(acts: dict[str, float], **details: tuple[str, float]) -> dict[str, Any]:
    """A ``/v1/systemone`` reply: listed acts at their probability, every other act at 0.01."""
    answers: dict[str, Any] = {
        k: {"type": "noul", "noul": acts.get(k, 0.01)} for k in ACT_QUESTIONS
    }
    for name, q in DETAIL_QUESTIONS.items():
        options = list(q["criteria"])
        top, p = details.get(name, (options[0], 0.99))
        rest = (1 - p) / (len(options) - 1)
        answers[name] = {
            "type": "choice", "choice": top, "confidence": p,
            "probabilities": {o: p if o == top else rest for o in options},
        }  # fmt: skip
    return {"model": "jev-1.14.0", "answers": answers, "usage": {"input_tokens": 2000}}


def _gate(line: str, acts: dict[str, float], ctx: CallContext = _OFFER, **details: Any):  # noqa: ANN202
    return gate(Answers.parse(_body(acts, **details)), line, ctx, _T, ref=_REF)


def test_one_clear_act_is_gated_with_the_number_from_code() -> None:
    out = _gate("I could do sixty five", {"price_ask": 0.95}, firmness=("counter", 0.95))
    assert out.acts is not None
    act = out.acts.acts[0]
    assert (act.type, act.pct, act.firmness, act.quote) == (
        "price_ask", 65.0, "counter", "I could do sixty five",
    )  # fmt: skip


@pytest.mark.parametrize(
    ("line", "acts", "details", "reason"),
    [
        ("ok sure", {"respond_to_offer": 0.95}, {"response": ("accept", 0.99)}, "below_strict"),
        ("ok sure", {"respond_to_offer": 0.99}, {"response": ("accept", 0.95)}, "below_strict"),
        ("No.", {"end_call": 0.95}, {}, "below_strict"),
        ("no more", {"list_done": 0.99}, {}, "no_list_open"),
        ("yes", {"readback_reply": 0.99}, {}, "no_readback_pending"),
        ("eight payments", {"rule": 0.99}, {}, "haiku_only:rule"),
        ("well", {"stall": 0.6}, {}, "unsure_act"),
        ("too low, why?", {"respond_to_offer": 0.95, "question": 0.95}, {}, "several_acts"),
        ("The file is open.", {}, {}, "no_act"),
        ("fifty is too low", {"respond_to_offer": 0.95}, {"response": ("reject", 0.95)},
         "unclaimed_number"),
        ("sixty or seventy", {"price_ask": 0.95}, {}, "price_number"),
        ("sixty five", {"price_ask": 0.95}, {"firmness": ("final", 0.6)}, "unsure_detail"),
    ],
)
def test_anything_less_falls_back(line: str, acts: Any, details: Any, reason: str) -> None:
    out = _gate(line, acts, **details)
    assert out.acts is None and out.reason == reason


def test_strict_acts_pass_above_the_strict_floor() -> None:
    accept = _gate("that works", {"respond_to_offer": 0.98}, response=("accept", 0.98))
    reject = _gate("that's too low", {"respond_to_offer": 0.92}, response=("reject", 0.92))
    assert accept.acts is not None and accept.acts.acts[0].response == "accept"
    assert reject.acts is not None and reject.acts.acts[0].response == "reject"


class _Nlu:
    """Fake ``nlu`` model with a first stage beside it; counts its calls."""

    def __init__(self, stage: Any) -> None:
        self.first_stage = stage
        self.calls = 0

    async def chat_text(self, *_: Any, **__: Any) -> str:
        self.calls += 1
        return '{"acts":[{"type":"stall","quote":"that works"}]}'


async def _analyze(tmp_path: Any, handler: Any, *, limit: int = 10**6, first: str = "jev"):  # noqa: ANN202
    metas: list[dict[str, Any]] = []
    stage = DecisionStage(
        "k", budget=DailyBudget(tmp_path / "b.db", limit_micros=limit), on_call=metas.append,
        thresholds=_T, transport=httpx.MockTransport(handler),
    )  # fmt: skip
    llm = _Nlu(stage)
    settings = offline_settings().model_copy(update={"nlu_mode": "llm", "nlu_first_stage": first})
    out = await analyze(
        "that works", "Does that work?", None, llm=llm, settings=settings, context=_OFFER, ref=_REF
    )
    await stage.aclose()
    return out, llm.calls, metas, stage.budget.spent_micros()


async def test_gated_line_skips_the_model_and_is_budgeted(tmp_path: Any) -> None:
    sent: list[httpx.Request] = []

    def ok(req: httpx.Request) -> httpx.Response:
        sent.append(req)
        return httpx.Response(200, json=_body({"respond_to_offer": 0.99}))

    out, calls, metas, spent = await _analyze(tmp_path, ok)
    assert out.accepts and calls == 0
    assert (metas[0]["event"], metas[0]["prompt_tokens"], spent) == ("decision_call", 2000, 84)
    assert str(sent[0].url) == API_URL and sent[0].headers["authorization"] == "Bearer k"
    body = json.loads(sent[0].content)
    assert set(body) == {"model", "state", "questions"}
    assert body["state"]["rep_line"] == "that works"


async def test_failure_spent_budget_and_off_use_the_model(tmp_path: Any) -> None:
    def down(_: httpx.Request) -> httpx.Response:
        return httpx.Response(529)

    def never(_: httpx.Request) -> httpx.Response:
        raise AssertionError("no call expected")

    _, calls, metas, spent = await _analyze(tmp_path, down)
    assert (calls, metas[0]["error"], spent) == (1, "http 529", 0)
    _, calls, metas, _ = await _analyze(tmp_path, never, limit=0)
    assert (calls, metas[0]["error"]) == (1, "budget exhausted")
    _, calls, metas, _ = await _analyze(tmp_path, never, first="off")
    assert (calls, metas) == (1, [])
    assert Settings.model_fields["nlu_first_stage"].default == "off"


@pytest.mark.parametrize("sid", _SCENARIOS)
async def test_request_never_carries_private_values(
    sid: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = offline_settings()
    call = load_scenario(resolve_scenario_dir(sid), rebase_to=date(2026, 10, 9))
    orch, creditor = new_autoplay_call(call, sid, settings=settings, audit=None)
    sent: list[str] = []
    maxes: set[int] = set()

    def spy(belief, neg):  # noqa: ANN001, ANN202
        ctx = build_call_context(belief, neg)
        last = orch.session.last_agent_line()
        state = build_request("", last, ctx)["state"]
        sent.append(json.dumps(state, separators=(",", ":")))
        # Phase 75b: the whole single-question body, with every act listed.
        sent.append(
            json.dumps(build_choice_request("", last, ctx, list(OPTIONS)), separators=(",", ":"))
        )
        if orch.session.last_max_bp is not None:
            maxes.add(orch.session.last_max_bp)
        return ctx

    monkeypatch.setattr(orch_mod, "build_call_context", spy)

    async def noop(_x) -> None:  # noqa: ANN001
        return None

    await run_autoplay(orch, creditor, on_agent=noop, on_creditor=noop)
    assert sent
    private = set(orch.session.private_blocklist)
    for bp in maxes:
        private |= {("pct", bp), ("pct", accept_line_bp(bp, settings.accept_line_pct_of_max_bp))}
    # Said by the rep, or offered by us: public (same exceptions as the rendered guard).
    private -= set(orch.session.creditor_numbers)
    private -= {("pct", bp) for bp in orch.session.neg.counters_offered}
    private -= {("pct", orch.session.neg.confirmed_bp)}
    for state in sent:
        for kind, value in private:
            if kind == "money":
                assert f":{value}," not in state and f":{value}}}" not in state, (sid, value)
            if kind == "pct":
                assert f":{value / 100}," not in state, (sid, value)
        assert not {(t.kind, t.value) for t in extract_tokens(state)} & private, sid
