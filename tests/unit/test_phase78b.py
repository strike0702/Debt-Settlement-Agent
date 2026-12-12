"""Phase 78b: one pinning test per fix.

- Terms revised after a CONFIRM keep the agreed price; the yes to a read-back is
  about the term (end to end: ``neg_terms_revised_after_agreement.yaml``).
- An accept that rests on a filler in a long line is dropped and audited (BB-5).
- "One more time, please?" is a repeat request, not an unread number (BB-4).
- A spoken decimal percent is one figure (BB-1).
"""

from __future__ import annotations

from datetime import date

import pytest

from app.adapter.engine_adapter import Affordability
from app.agent.nlu.acts import verify_acts
from app.agent.nlu.context import CallContext
from app.agent.numbers import extract_tokens
from app.agent.policy import Intent, NegotiationState, Phase, decide
from app.agent.policy.moves import _confirm_key
from app.config import Settings
from app.domain.belief import BeliefState
from app.domain.nlu_types import PriceAskAct, RepeatRequestAct, RespondToOfferAct
from app.domain.scenario import load_scenario
from app.store.audit import AuditLog

_REF = date(2026, 10, 9)


def _accept(quote: str) -> RespondToOfferAct:
    return RespondToOfferAct(type="respond_to_offer", response="accept", quote=quote)


@pytest.mark.parametrize("phase", [Phase.CONFIRM, Phase.DISCOVERY])  # DISCOVERY: after a clarify
@pytest.mark.parametrize(
    ("counters", "ask", "agreed"),
    [([4500, 5900], 6500, 6500), ([3100, 4500], 6500, 4500)],
    ids=["their-firm-price", "our-counter"],
)
def test_yes_to_a_revised_term_keeps_the_agreed_price(
    counters: list[int], ask: int, agreed: int, phase: Phase
) -> None:
    b = BeliefState(load_scenario("fixtures/demo").client)
    rules = {"max_payments": 8, "min_payment_cents": 10000, "payment_structure": "even"}
    for field, value in rules.items():
        b.observe(field, value, "rep", 1, verified=True, hedged=False)
    key = _confirm_key(b, agreed)
    b.observe("first_payment_date", date(2026, 12, 15), "rep", 5, verified=True, hedged=False)
    # The model read the line as an accept only: code makes it the read-back reply.
    ctx = CallContext(awaiting="readback", awaiting_field="first_payment_date")
    line = "Yes, that works for us."
    turn = verify_acts([_accept(line)], line, context=ctx, ref=_REF).to_rep_turn()
    assert turn.readback == "confirm"
    neg = NegotiationState(
        turn_idx=6, ask_bp=ask, counters_offered=counters, confirmed_bp=agreed,
        last_confirm_key=key, phase=phase,
    )  # fmt: skip
    afford = Affordability(
        max_bp=10000, curve=(True,) * 100, feasible_bps=list(range(100, 10001, 100))
    )
    action = decide(b, neg, turn, afford, context=ctx, settings=Settings(max_turns=24))
    assert (action.intent, action.reason) == (Intent.CONFIRM_SCHEDULE, "terms_revised")
    assert action.facts["settlement_pct"].value == agreed


def test_a_filler_is_an_accept_only_when_it_is_most_of_the_line() -> None:
    audit = AuditLog(":memory:")
    for quote, line in (
        ("Yeah", "Yeah, I hear you, but my manager wants to see a lot more on this account."),
        ("okay", "Right, okay, so what I would need from you is a much better number."),
        ("Sure", "Sure, but I still have to run that by the client on our side."),
    ):
        turn = verify_acts([_accept(quote)], line, ref=_REF, audit=audit, call_id="c")
        assert not turn.accepts, line
    assert [e["type"] for e in audit.for_call("c")] == ["nlu_act_rejected_filler"] * 3
    for quote, line in (
        ("Yeah", "Yeah, okay, sure."),
        ("Sure", "Sure, go ahead."),
        ("Yeah", "Yeah, I talked to my manager this morning and that works for us."),
    ):
        assert verify_acts([_accept(quote)], line, ref=_REF).accepts, line


@pytest.mark.parametrize(
    ("line", "cue_alone"),
    [
        ("One more time, please?", True),
        ("Sorry, once more?", True),
        ("Run the numbers by me one more time?", False),
        ("Can you read me that one again?", False),
    ],
)
def test_one_in_a_repeat_request_is_not_an_unread_number(line: str, cue_alone: bool) -> None:
    repeat = RepeatRequestAct(type="repeat_request", quote=line)
    assert verify_acts([repeat], line, ref=_REF).to_rep_turn().repeat_only
    assert verify_acts([], line, ref=_REF).to_rep_turn().repeat_only is cue_alone


@pytest.mark.parametrize(
    ("said", "bp"),
    [
        ("forty five point five percent", 4550),
        ("forty-two and a half percent", 4250),
        ("forty five point two five percent", 4525),
        ("45 point 5 percent", 4550),
    ],
)
def test_a_spoken_decimal_percent_is_one_figure(said: str, bp: int) -> None:
    assert [(t.kind, t.value, t.raw) for t in extract_tokens(f"We need {said}.")] == [
        ("pct", bp, said)
    ]
    for pct, kept in ((bp / 100, bp / 100), (5, None), (1, None), (bp // 100, None)):
        act = PriceAskAct(type="price_ask", pct=pct, quote=said, firmness="counter")
        assert verify_acts([act], f"We need {said}.", ref=_REF).settlement_ask_pct == kept
