"""Phase 80 price moves, each behind a default-off setting.

- ``shrinking_steps``: raises of 1/2, 1/3, 1/6 of the gap to min(ask, line); one hold.
- ``adaptive_anchor``: a first offer nearer the rep's when they open near the line.
- ``warn_with_raise``: the warning before a handoff also raises our offer a little.
- ``term_trade_when_firm``: one better term for a lower price before the handoff,
  end to end through the orchestrator and the engine, and what the sim rep answers.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from app.adapter.engine_adapter import Affordability
from app.agent.effects import apply_effects
from app.agent.orchestrator import Orchestrator
from app.agent.policy import Action, Intent, NegotiationState, Phase, decide
from app.agent.policy.ladder import NEAR_LINE_BP, adaptive_ratio, shrink_bp
from app.agent.policy.moves import term_trade_action
from app.agent.reasons import reason_short, reason_text
from app.agent.session import CallSession
from app.config import Settings
from app.domain.belief import BeliefState
from app.domain.scenario import load_scenario
from app.store.audit import AuditLog
from sim.creditor import CreditorPolicy
from sim.scenarios import generate_one
from tests.acts_helpers import acts_turn, rule_act

_LINE = 4500  # 75% of a 60% ceiling
_REF = date(2026, 12, 14)
_AFFORD = Affordability(
    max_bp=6000, feasible_bps=list(range(100, 6001, 100)), curve=tuple(i < 60 for i in range(100))
)
_FLAGS = ("shrinking_steps", "adaptive_anchor", "warn_with_raise", "term_trade_when_firm")


def _settings(**flags: bool) -> Settings:
    return Settings(
        max_turns=24, max_counters=6, warn_before_handoff=True, label_final_offer=True,
        round_counters=False, nlg_mode="template", nlu_mode="oracle",
        **{**dict.fromkeys(_FLAGS, False), **flags},
    )  # fmt: skip


class _Call:
    """Ask by ask through ``decide``, applying each move's effects as the call does."""

    def __init__(self, **flags: bool) -> None:
        self.cfg = _settings(**flags)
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


def test_flags_are_off_by_default() -> None:
    not_adopted = ("adaptive_anchor", "term_trade_when_firm")
    assert not any(Settings.model_fields[f].default for f in not_adopted)


# --- shrinking steps ---------------------------------------------------------------


@pytest.mark.parametrize("asks", [[60] * 5, [60, 60, 59, 58, 57]], ids=["holding", "slow"])
def test_steps_shrink_and_the_third_reaches_the_line(asks: list[float]) -> None:
    call = _Call(shrinking_steps=True)
    offers = [_bp(call.ask(a)) for a in asks]
    assert offers == [3100, 3100, 3800, 4200, _LINE]  # anchor, the one hold, +7, +4, +3


def test_shrinking_raises_are_legal_and_never_pass_the_target() -> None:
    legal = [3000, 3300, 4100, 4400]
    assert shrink_bp(prev=3000, target=4500, raises=0, legal=legal) == 3300  # 3750 rounded down
    assert shrink_bp(prev=3300, target=3400, raises=0, legal=legal) is None
    assert shrink_bp(prev=3300, target=4500, raises=9, legal=legal) == 4400


# --- adaptive anchor ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("ask", "offer"), [(51, 3100), (50, 3800), (45, 3800), (40, 3400), (39, 2700)]
)
def test_anchor_moves_to_the_midpoint_only_near_the_line(ask: float, offer: int) -> None:
    near = abs(ask * 100 - _LINE) <= NEAR_LINE_BP
    ratio = adaptive_ratio(ask_bp=int(ask * 100), line_bp=_LINE, anchor_ratio=0.7)
    assert ratio == (0.85 if near else 0.7)
    assert _bp(_Call(adaptive_anchor=True).ask(ask)) == offer < _LINE


# --- warning with a raise ----------------------------------------------------------


def test_warning_raises_by_a_quarter_of_the_gap_then_hands_off() -> None:
    call = _Call(warn_with_raise=True)
    call.ask(60)
    warning = call.ask(55, firm=True)
    assert (warning.intent, warning.reason) == (Intent.COUNTER, "above_line_warning_raise")
    assert _bp(warning) == 3400  # 31 + a quarter of 14 = 34.5
    assert "I can move to {counter_pct}" in (warning.template_override or "")
    assert {f.value for f in warning.facts.values()} == {3400, 90000}  # no line, no ceiling
    assert "34%" in reason_text(warning, _REF)
    assert reason_short(warning.intent, warning.reason)
    assert len(call.session.neg.counter_turns) == 2
    assert call.ask(55, firm=True).reason == "above_accept_line"


@pytest.mark.parametrize(
    ("standing", "said", "reason"),
    [
        (4300, 4400, "above_line_warning_raise"),  # a quarter is under a point: next legal bp
        (_LINE, _LINE, "above_line_warning"),  # no room: the plain warning
    ],
)
def test_warning_raise_at_the_top_of_our_range(standing: int, said: int, reason: str) -> None:
    call = _Call(warn_with_raise=True)
    call.session.neg.counters_offered = [standing]
    warning = call.ask(55, firm=True)
    assert (_bp(warning), warning.reason) == (said, reason)


def test_a_warning_on_the_opening_number_has_no_offer_to_raise() -> None:
    warning = _Call(warn_with_raise=True).ask(55, firm=True)
    assert (_bp(warning), warning.reason) == (3100, "above_line_warning")


# --- term trade --------------------------------------------------------------------


class _Live:
    """A demo-client call through the orchestrator; the rep's acts are given (oracle)."""

    def __init__(self, **flags: bool) -> None:
        self.audit = AuditLog(":memory:")
        self.session = CallSession(scenario=load_scenario("fixtures/demo"))
        self.orch = Orchestrator(
            self.session, llm=None, settings=_settings(**flags), audit=self.audit, auto_ack=True
        )

    async def say(self, text: str, **acts: Any) -> Any:
        return await self.orch.on_creditor_text(text, oracle=acts_turn(quote=text, **acts))

    async def firm_twice(self) -> Any:
        """Rules, a first ask, then a firm 95% (warned) and the same again."""
        await self.orch.start()
        await self.say(
            "Six payments, one twenty minimum, even.",
            terms=[
                rule_act("max_payments", 6, "Six"),
                rule_act("min_payment_cents", 12000, "one twenty"),
                rule_act("payment_structure", "even", "even"),
            ],
        )
        await self.say("95%", stance="counter", settlement_ask_pct=95)
        warned = await self.say("95%", settlement_ask_pct=95, firm=True)
        assert warned.action.reason == "above_line_warning"
        return await self.say("95%", settlement_ask_pct=95, firm=True)


async def test_term_trade_is_offered_once_and_is_engine_feasible() -> None:
    call = _Live(term_trade_when_firm=True)
    trade = await call.firm_twice()
    assert (trade.action.intent, trade.action.reason) == (Intent.COUNTER_TERMS, "term_trade")
    said = " ".join(text for _, text in trade.sentences)
    assert said.startswith("If ") and trade.action.facts["counter_pct"].render(_REF) in said
    events = call.audit.for_call(call.session.call_id)
    found = [e["payload"] for e in events if e["type"] == "term_trade"]
    assert len(found) == 1 and found[0]["bp"] == _bp(trade.action)
    assert call.session.last_max_bp is not None
    assert _bp(trade.action) <= call.session.last_max_bp * 3 // 4
    assert reason_short(trade.action.intent, "term_trade")
    # Refused: no second trade, the usual handoff.
    again = await call.say("No.", stance="reject")
    assert (again.action.intent, again.action.reason) == (Intent.ESCALATE, "above_accept_line")


async def test_a_yes_to_the_trade_agrees_to_its_term_and_its_price() -> None:
    call = _Live(term_trade_when_firm=True)
    trade = (await call.firm_twice()).action
    fact = next(f for k, f in trade.facts.items() if k.startswith("alt_"))
    yes = (await call.say("Yes, we can do that.", stance="accept")).action
    assert yes.intent == Intent.CONFIRM_SCHEDULE  # the engine has a plan on the new terms
    assert yes.facts["settlement_pct"].value == _bp(trade)
    assert call.session.belief.get(fact.id.removeprefix("alt_")).value == fact.value
    if fact.kind == "count":
        assert yes.facts["num_payments"].value <= fact.value


async def test_after_a_refused_trade_a_later_yes_is_to_our_price() -> None:
    call = _Live(term_trade_when_firm=True)
    trade = (await call.firm_twice()).action
    lower = (await call.say("70%", stance="reject", settlement_ask_pct=70)).action
    assert lower.intent == Intent.COUNTER  # they came down: back to the ladder
    assert call.session.neg.pending_terms_alt is None
    yes = (await call.say("OK.", stance="accept")).action
    assert yes.facts["settlement_pct"].value == _bp(lower)
    fields = [k.removeprefix("alt_") for k in trade.facts if k.startswith("alt_")]
    assert call.session.belief.get(fields[0]).value != trade.facts[f"alt_{fields[0]}"].value


async def test_no_trade_after_a_confirm_or_with_the_setting_off() -> None:
    assert (await _Live().firm_twice()).action.reason == "above_accept_line"
    call = _Call(term_trade_when_firm=True)
    neg = call.session.neg
    neg.counters_offered, neg.line_warned, neg.confirmed_bp = [3100], True, 4000
    neg.countered_since_confirm = True
    turn = acts_turn(settlement_ask_pct=55, firm=True)
    trade = ("max_payments", 3, 4500)
    move = decide(call.belief, neg, turn, _AFFORD, settings=call.cfg, term_trade=trade)
    assert move.reason == "above_accept_line"


@pytest.mark.parametrize(
    ("payments", "bp", "takes"),
    [(3, 5000, True), (3, 4900, False), (7, 5000, False)],
    ids=["fits", "price-under-floor", "breaks-a-rule"],
)
async def test_sim_rep_takes_a_trade_only_within_its_rules_and_floor(
    payments: int, bp: int, takes: bool
) -> None:
    base = generate_one("flexible", "deal", seed=101)
    rules = replace(base.true_rules, max_payments=6)
    rep = CreditorPolicy(replace(base, true_rules=rules, floor_bp=5000))
    move = term_trade_action(field="max_payments", value=payments, bp=bp, effects=[])
    reply = (await rep.respond(move)).analysis
    assert (reply.accepts, reply.rejects) == (takes, not takes)
