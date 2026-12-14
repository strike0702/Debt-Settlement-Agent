"""Negotiation rules as properties and edge cases (spec/DESIGN.md ADR 4, 7, 10; DECISIONS D24)."""

from __future__ import annotations

import asyncio
import random

import pytest

from app.agent.orchestrator import Orchestrator
from app.agent.session import CallSession
from app.domain.nlu_types import RepTurn
from app.domain.scenario import SCENARIOS_ROOT, load_scenario
from tests.blackbox.calls import BALLOON, RULES, accept, ask, play, repeat
from tests.wsutil import offline_settings

ENDED = ("CONFIRM_SCHEDULE", "ESCALATE")


def until_end(moves):
    out = []
    for m in moves:
        out.append(m)
        if m[0] in ENDED:
            break
    return out


@pytest.mark.parametrize(
    ("scenario", "rules", "line"),
    [
        ("easy_deal", RULES, 7500),
        ("haggling_rep", RULES, 7500),
        ("balloon_structure", BALLOON, 5775),
    ],
)
def test_random_haggles_keep_every_price_rule(scenario, rules, line):
    # ADR 7: never above the accept line, never above the rep's own number, offers never go back
    # down, at most six counteroffers, and the call ends as a deal or a hand-off.
    rng = random.Random(f"bb-{scenario}")
    for _ in range(12):
        price, asks = rng.randint(50, 100), []
        for _ in range(12):
            asks.append((price, "final" if rng.random() < 0.15 else "counter"))
            price = max(30, price - rng.choice([0, 0, 0, 1, 2, 5, 10]))
        moves = until_end(play(scenario, rules, *(ask(*a) for a in asks))[1:])
        tag = f"{scenario} asks {asks[: len(moves)]} moves {[(m[0], m[1]) for m in moves]}"
        assert moves[-1][0] in ENDED, f"no end after 12 replies: {tag}"
        offers = [m[2]["counter_pct"] for m in moves if m[0] == "COUNTER"]
        assert offers == sorted(offers), f"offers went down {offers}: {tag}"
        assert len(offers) <= 6, f"{len(offers)} counters: {tag}"
        for (pct, _), m in zip(asks, moves, strict=False):
            figure = m[2].get("counter_pct") or m[2].get("settlement_pct")
            if figure is not None:
                assert figure <= min(line, pct * 100), f"{figure} bp against ask {pct}%: {tag}"


def test_first_number_is_always_countered():
    # ADR 7 "First number": 70% of the lower of their ask and the line
    for pct in (40, 60, 74, 100):
        want = int(min(pct, 75) * 0.7) * 100
        intent, _, facts, _ = play("easy_deal", RULES, ask(pct))[-1]
        assert (intent, facts.get("counter_pct")) == ("COUNTER", want), (
            f"{pct}%: {intent} {facts}, want {want}"
        )


def test_lowest_possible_number_is_accepted_straight_away():
    # ADR 7 "First number": accepted at once only if no lower percentage can be scheduled.
    # 8% of $1,250 is $100, exactly one minimum payment, so nothing lower has a plan.
    intent, _, facts, said = play("easy_deal", RULES, ask(8))[-1]
    assert (intent, facts.get("settlement_pct")) == ("CONFIRM_SCHEDULE", 800), f"{intent} {facts}"
    assert "1 payment of" in said, f"D9 singular count: {said}"


def test_counter_cap_accepts_below_the_line():
    # ADR 7 "Cap": after six counters, accept if their number is at or below the line. With the
    # D32 raises a rep who only comes down meets our offer before the cap, so this one starts
    # above the line and goes back up from 70% to 73% at the end, above our 70% offer.
    asks = (ask(94), ask(89), ask(89), ask(80, "final"), ask(70), ask(70), ask(73))
    moves = until_end(play("easy_deal", RULES, *asks)[1:])
    offers = [m[2]["counter_pct"] for m in moves if m[0] == "COUNTER"]
    assert len(offers) == 6 and offers[-1] < 7300, f"{[m[:2] for m in moves]}"
    assert moves[-1][0] == "CONFIRM_SCHEDULE" and moves[-1][2]["settlement_pct"] == 7300, (
        f"{moves[-1]}"
    )


def test_counter_cap_hands_off_above_the_line():
    # ADR 7 "Cap": after six counters and still above the line, a person takes over
    moves = until_end(play("easy_deal", RULES, *(ask(p) for p in range(99, 89, -1)))[1:])
    assert [m[0] for m in moves] == ["COUNTER"] * 6 + ["ESCALATE"], f"{[m[:2] for m in moves]}"


@pytest.mark.xfail(strict=True, reason="BB-6: the loop guard hands off before the third raise")
@pytest.mark.parametrize("pct", [60, 70, 74])
def test_repeated_price_below_the_line_gets_every_raise(pct):
    # DECISIONS D32: the third raise reaches the lower of their ask and our line. A rep who only
    # repeats a price below the line must be raised all the way to it before any loop-guard
    # hand-off (user decision, 2026-12-15).
    moves = until_end(play("easy_deal", RULES, *[ask(pct)] * 7)[1:])
    figures = [m[2].get("counter_pct") or m[2].get("settlement_pct") for m in moves]
    assert pct * 100 in figures, f"{pct}%: {[m[:2] for m in moves]} {figures}"


def test_stalling_rep_is_handed_off():
    # ADR 7 "Loop guard": never the same question a third time, or four replies that add nothing
    stall = ("Let me check on that.", [{"type": "stall", "quote": "Let me check on that."}])
    moves = play("easy_deal", RULES, *[stall] * 5)
    assert [m[0] for m in moves].count("ASK_SETTLEMENT") <= 2, f"{[m[:2] for m in moves]}"
    assert moves[4][0] == "ESCALATE", f"{[m[:2] for m in moves]}"


def test_bare_amount_is_questioned_then_used_as_the_total():
    # ADR 6: a bare demanded amount always gets "total or per payment?". $600 of $1,250 is 48%.
    bare = (
        "We would need $600 from the client.",
        [],
        {"amount_ambiguous_cents": 60000, "amount_ambiguous_quote": "$600"},
    )
    moves = play("easy_deal", RULES, bare, ("That's the total.", []))
    assert moves[1][0] == "CLARIFY", f"{moves[1]}"
    assert (moves[2][0], moves[2][2].get("counter_pct")) == ("COUNTER", 3300), f"{moves[2]}"


@pytest.mark.parametrize(
    ("tier", "quote"),
    [
        ((1, 2, 5000), "Payments one to two at least $50"),  # below the $100 minimum
        ((9, None, 20000), "From the ninth payment at least $200"),
    ],
)  # past the 8-payment maximum
def test_tier_that_contradicts_a_known_rule_is_asked_about(tier, quote):
    # known_rules.parse_known_rules / moves.tier_conflict docstrings: at or above the minimum,
    # within the maximum
    rules = (
        RULES[0].replace("even payments", "flexible schedule"),
        [
            *RULES[1][:2],
            {
                "type": "state_rule",
                "field": "payment_structure",
                "value": "flexible",
                "quote": "flexible schedule",
            },
        ],
    )
    item = {
        "type": "rule_item",
        "list": "tiers",
        "from_payment": tier[0],
        "to_payment": tier[1],
        "min_cents": tier[2],
        "quote": quote,
    }
    announce = (
        "I need to define two payment tiers.",
        [
            {
                "type": "announce_rules",
                "field": "min_payment_tiers",
                "count": 2,
                "quote": "define two payment tiers",
            }
        ],
    )
    move = play("easy_deal", rules, announce, (quote, [item]))[-1]
    assert move[0] == "CLARIFY", f"{move}"


@pytest.mark.parametrize(
    "line",
    [
        "Come again?",
        "Sorry, I didn't catch that.",
        "Could you repeat that one more time?",
        "What was your last offer again?",
        "What was that?",
        "Say that again please.",
        "Pardon me?",
    ],
)
def test_repeat_phrases_resay_the_offer(line):
    # D24: a repeat request says the last move again from the same facts
    move = play("easy_deal", RULES, ask(70), repeat(line))[-1]
    assert (move[0], move[1], move[2].get("counter_pct")) == ("COUNTER", "repeat_request", 4900), (
        f"{line!r}: {move}"
    )


def test_one_more_time_is_a_repeat_request():
    # D24 was decided because the agent asked a rep who had not heard it to say it another way
    move = play("easy_deal", RULES, ask(70), repeat("One more time, please?"))[-1]
    assert (move[0], move[1]) == ("COUNTER", "repeat_request"), f"{move}"


def call(scenario="easy_deal"):
    sc = load_scenario(SCENARIOS_ROOT / scenario)
    return Orchestrator(CallSession(scenario=sc), settings=offline_settings(), auto_ack=False)


async def say(orch, turn, hear=True):
    utt = await orch.on_creditor_text(turn[0], oracle=RepTurn.model_validate({"acts": turn[1]}))
    ids = [s[0] for s in utt.sentences]
    if hear:
        await orch.on_sentence_done(ids)
    return utt


async def opened(orch):
    await orch.on_sentence_done([s[0] for s in (await orch.start()).sentences])
    await say(orch, RULES)


def bp(utt, key="counter_pct"):
    return utt.action.facts[key].value


def test_unheard_offer_is_rolled_back():
    # ADR 4: a barge that heard none of the reply undoes the whole turn, so 60% is their first
    # number again
    async def go():
        orch = call()
        await opened(orch)
        first = await say(orch, ask(70), hear=False)
        await orch.on_barge_in([])
        return bp(first), bp(await say(orch, ask(60)))

    assert asyncio.run(go()) == (4900, 4200), "70% of 70 unheard, then 70% of 60 as a first number"


def test_heard_offer_survives_a_barge():
    # ADR 4: if the rep heard the offer before talking over it, the offer stands and a yes agrees to
    # it
    async def go():
        orch = call()
        await opened(orch)
        utt = await say(orch, ask(70), hear=False)
        await orch.on_barge_in([s[0] for s in utt.sentences])
        return await say(orch, accept())

    utt = asyncio.run(go())
    assert utt.action.intent == "CONFIRM_SCHEDULE" and bp(utt, "settlement_pct") == 4900, (
        f"{utt.action.intent}"
    )


def test_agreement_commits_only_when_the_proposal_is_heard():
    # ADR 4: agreed terms commit when the sentence was heard, not when it was written
    async def go():
        orch = call()
        await opened(orch)
        await say(orch, ask(45))
        await say(orch, accept())
        utt = await say(orch, accept("Yes, that schedule works."), hear=False)
        before = orch.session.agreement
        await orch.on_sentence_done([s[0] for s in utt.sentences])
        return utt.action.intent, before, orch.session.agreement

    intent, before, after = asyncio.run(go())
    assert intent == "PROPOSE_WRAP" and before is None and after is not None, (
        f"{intent} {before} {after}"
    )
