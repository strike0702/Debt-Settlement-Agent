"""Phase 81: an unread number never acts on an older value; a question during a read-back
is not a failed answer; a dangling voice fragment waits for the rest of its line.

The whole calls are scripts (``eval/scripted_calls/scripts``: ``neg_split_number``,
``neg_question_during_readback``, ``price_repeated_below_line``).
"""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import pytest

from app.agent.nlu import CallContext, verify_acts
from app.agent.policy import Intent, decide
from app.agent.policy.cascade import rep_turn_progress
from app.domain.belief import BeliefState
from app.domain.nlu_types import ActList
from app.voice.pipeline import turns as turns_mod
from app.voice.pipeline.rules import ends_mid_phrase
from app.voice.pipeline.turns import VoiceTurns
from tests.acts_helpers import acts_turn
from tests.unit.test_policy import _afford, _belief, _neg
from tests.unit.test_voice_pipeline import CountingOrch, FakeCall

REF = date(2026, 10, 9)
_FINAL_COUNTER = {
    "turn_idx": 5, "ask_bp": 7000, "counters_offered": [4900, 5900], "counter_turns": [3, 4],
    "ask_at_last_counter": 7000, "final_counter_ask": 7000,
}  # fmt: skip


def _ready() -> BeliefState:
    return _belief(max_payments=8, min_payment_cents=10000, payment_structure="even")


@pytest.mark.parametrize("stance", ["stall", "accept", "other"])
def test_an_unread_number_never_accepts_or_restates_an_older_price(stance: str) -> None:
    turn = acts_turn(stance=stance, unaccounted_numbers=["Sixty five percent"])
    action = decide(_ready(), _neg(**_FINAL_COUNTER), turn, _afford(max_bp=10000))
    assert (action.intent, action.reason) == (Intent.CLARIFY, "unaccounted_number")
    assert not action.facts
    # Without the unread number the same final counter still settles (unchanged rule).
    plain = decide(
        _ready(), _neg(**_FINAL_COUNTER), acts_turn(stance="stall"), _afford(max_bp=10000)
    )
    assert plain.intent == Intent.CONFIRM_SCHEDULE


def _verify(line: str, *acts: dict[str, Any], **ctx: Any) -> Any:
    return verify_acts(
        ActList.model_validate({"acts": list(acts)}), line,
        context=CallContext(**ctx), last_agent_line="Would that work?", ref=REF,
    )  # fmt: skip


def test_a_yes_beside_an_unread_number_is_dropped_unless_it_repeats_our_figure() -> None:
    heard = {("pct", 5900)}
    yes = {"type": "respond_to_offer", "response": "accept"}
    new = _verify("Yes, sixty five percent is", {**yes, "quote": "Yes"}, heard_numbers=heard)
    assert new.unaccounted_numbers == ["sixty five percent"] and not new.accepts
    ours = _verify(
        "Yes, fifty nine percent works", {**yes, "quote": "works"}, heard_numbers=heard
    )
    assert ours.accepts and ours.unaccounted_numbers == []
    thing = _verify("Yes, that one works", {**yes, "quote": "works"}, heard_numbers=heard)
    assert thing.accepts and thing.unaccounted_numbers == []


@pytest.mark.parametrize(
    ("line", "asks"),
    [
        ("Can I list the payment options?", True),
        ("Let me go over the choices", True),
        ("Let me check with my manager.", False),
        ("Let me know.", False),
    ],
)
def test_a_request_for_the_floor_is_read_as_a_question(line: str, asks: bool) -> None:
    out = _verify(line, {"type": "stall", "quote": line})
    assert out.to_rep_turn().has("question") is asks


def test_go_aheads_are_capped_so_a_question_loop_still_ends() -> None:
    key = "ASK:max_payments"
    neg = _neg(turn_idx=3, question_counts={key: 1}, last_question_key=key)
    question = acts_turn(asks_question=True)
    said = []
    for _ in range(4):
        # A go-ahead turn is not held against the rep; past the cap it is.
        progress = rep_turn_progress(question, neg, [])
        action = decide(_belief(), neg, question, None)
        said.append((action.intent, progress))
        for e in action.effects:
            if e.kind == "note_question":
                k = e.data["key"]
                neg.question_counts[k] = neg.question_counts.get(k, 0) + 1
    assert said == [
        (Intent.ASK, True), (Intent.ASK, True), (Intent.ASK, False), (Intent.ESCALATE, False),
    ]  # fmt: skip
    assert action.reason == "repeated_question"


# ---------------------------------------------------------------- voice


def test_dangling_words() -> None:
    assert ends_mid_phrase("Sixty five percent is") and ends_mid_phrase("We can do six and")
    assert not ends_mid_phrase("That is what it is.") and not ends_mid_phrase("Correct")


async def test_a_dangling_final_is_joined_with_the_next_one() -> None:
    call = FakeCall(CountingOrch())
    turns = VoiceTurns(call, eager=False)
    first = asyncio.create_task(turns.on_final("Sixty five percent is"))
    await asyncio.sleep(0)
    turns.on_rep_started()
    assert call.orch.turns == []
    await turns.on_final("the lowest we can go.")
    await first
    assert call.orch.turns == ["Sixty five percent is the lowest we can go."]
    assert call.shown == call.orch.turns and len(call.emitted) == 1


async def test_a_dangling_final_goes_on_alone_after_the_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(turns_mod, "DANGLING_WAIT_S", 0.01)
    call = FakeCall(CountingOrch())
    turns = VoiceTurns(call, eager=True)
    turns.on_eager("Sixty five percent is")
    await turns.on_final("Sixty five percent is")
    assert call.orch.turns == ["Sixty five percent is"] and len(call.emitted) == 1
    await turns.on_final("the lowest we can go.")
    assert call.orch.turns[1:] == ["the lowest we can go."]
