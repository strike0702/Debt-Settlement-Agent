"""Phase 79 price moves, each behind a default-off setting.

- ``warn_before_handoff``: one warning for a firm ask above the line, then a handoff.
- ``label_final_offer``: the raise to the top of our range says it is our best.
- ``round_counters``: a multiple of 5% at most 2 points below the computed counter.

End to end, with all three on: ``eval/scripted_calls/scripts/price_min_75_warned.yaml``.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.adapter.engine_adapter import Affordability
from app.agent.effects import apply_effects
from app.agent.policy import Action, Intent, NegotiationState, Phase, decide
from app.agent.policy.ladder import round_bp
from app.agent.reasons import reason_short, reason_text
from app.agent.session import CallSession
from app.config import Settings
from app.domain.belief import BeliefState
from app.domain.scenario import load_scenario
from tests.acts_helpers import acts_turn

_LINE = 4500  # 75% of a 60% ceiling
_AFFORD = Affordability(
    max_bp=6000, feasible_bps=list(range(100, 6001, 100)), curve=tuple(i < 60 for i in range(100))
)
_OFF = {"warn_before_handoff": False, "label_final_offer": False, "round_counters": False}


class _Call:
    """Ask by ask through ``decide``, applying each move's effects as the call does."""

    def __init__(self, **flags: bool) -> None:
        # Every flag is set, so these tests do not depend on the defaults.
        self.cfg = Settings(max_turns=24, max_counters=6, **{**_OFF, **flags})
        scenario = load_scenario("fixtures/demo")
        self.session = CallSession(scenario=scenario)
        self.session.neg = NegotiationState(phase=Phase.NEGOTIATE)
        self.belief = BeliefState(scenario.client)
        rules = {"max_payments": 6, "min_payment_cents": 12000, "payment_structure": "even"}
        for name, value in rules.items():
            self.belief.observe(name, value, "rep", 1, verified=True, hedged=False)

    def ask(self, pct: float, *, firm: bool = False) -> Action:
        neg = self.session.neg
        neg.turn_idx += 1
        turn = acts_turn(stance="counter", settlement_ask_pct=pct, firm=firm)
        action = decide(
            self.belief, neg, turn, _AFFORD, settings=self.cfg, counter_offer_total_cents=90000
        )
        apply_effects(self.session, action.effects)
        return action


def _bp(action: Action) -> int:
    return int(action.facts["counter_pct"].value)  # type: ignore[arg-type]


@pytest.mark.parametrize("opening_firm", [False, True], ids=["after-a-counter", "opening"])
def test_first_firm_ask_above_the_line_is_warned_the_second_hands_off(opening_firm: bool) -> None:
    call = _Call(warn_before_handoff=True)
    offer = 3100  # 0.7 × the line
    if not opening_firm:
        assert _bp(call.ask(60)) == offer
    warning = call.ask(55, firm=True)
    assert (warning.intent, warning.reason) == (Intent.COUNTER, "above_line_warning")
    assert _bp(warning) == offer
    said = warning.template_override or ""
    assert said.startswith("That's well beyond what I can agree to on this call.")
    assert ("still" in said) is not opening_firm  # nothing was standing before the opening
    # The line and the ceiling stay out of the move and of what the trace says.
    assert {f.value for f in warning.facts.values()} == {offer, 90000}
    assert all(f.visibility == "PUBLIC" for f in warning.facts.values())
    assert "31%" in reason_text(warning, date(2026, 12, 13))
    assert reason_short(warning.intent, warning.reason)
    again = call.ask(55, firm=True)
    assert (again.intent, again.reason) == (Intent.ESCALATE, "above_accept_line")


def test_after_a_warning_a_move_below_the_line_is_the_normal_ladder() -> None:
    call = _Call(warn_before_handoff=True)
    call.ask(60)
    call.ask(55, firm=True)
    move = call.ask(43)
    assert (move.intent, _bp(move)) == (Intent.COUNTER, 3700)  # 31 + half of 55 → 43
    final = call.ask(43, firm=True)  # firm below the line: never a second warning or a handoff
    assert (final.intent, final.reason) == (Intent.COUNTER, "final_counter")


def test_no_warning_once_the_counters_are_used_up() -> None:
    call = _Call(warn_before_handoff=True)
    call.ask(60)
    call.session.neg.counter_turns = list(range(6))
    assert call.ask(55, firm=True).reason == "above_accept_line"


def test_only_the_last_step_is_called_our_best() -> None:
    call = _Call(label_final_offer=True)
    moves = [call.ask(60) for _ in range(4)]  # anchor, hold, half step, step to the line
    assert [_bp(m) for m in moves] == [3100, 3100, 3800, _LINE]
    best = ["best I can do today" in (m.template_override or "") for m in moves]
    assert best == [False, False, False, True]


def test_round_bp() -> None:
    legal = list(range(100, 6801, 100))
    assert round_bp(4700, prev=0, legal=legal) == 4500
    assert round_bp(5300, prev=0, legal=legal) == 5300  # 50 is 3 points away; 55 is up
    assert round_bp(4700, prev=4500, legal=legal) == 4700  # must stay a raise
    assert round_bp(4700, prev=0, legal=[b for b in legal if b != 4500]) == 4700
    assert round_bp(6700, prev=0, legal=legal[:-1]) == 6700  # the top of our range stays exact


def test_counters_are_rounded_when_the_setting_is_on() -> None:
    assert _bp(_Call(round_counters=True).ask(60)) == 3000
    assert _bp(_Call().ask(60)) == 3100
