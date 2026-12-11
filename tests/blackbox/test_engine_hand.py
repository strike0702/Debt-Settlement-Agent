"""Hand-computed engine cases. Each total can be checked on paper from spec/ENGINE.md section 1."""

from __future__ import annotations

from datetime import date

import pytest

from app.adapter.validator import validate
from feasibility.engine import evaluate, evaluate_offer, is_feasible
from feasibility.models import Offer, offer_total_cents, program_fee_cents
from tests.blackbox.bb_oracle import engine_vector, make_client, make_rules, problem_for

JAN31, FEB28, MAR31 = date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)

# $100 today and $100 on the 15th of January to April: $200, $300 and $400 are there on the
# three month-ends that fit before the last draft.
LADDER = make_client(10000, [10000] * 4)


def ladder(bp, objective="fee_first", balance=50000, policy="front_loaded", cushion=0, **rules):
    p = problem_for(
        LADDER,
        make_rules(min_payment_cents=1000, **rules),
        balance,
        fee_policy=policy,
        min_cushion_cents=cushion,
    )
    return evaluate(p, bp, objective)


@pytest.mark.parametrize(
    ("balance", "bp", "total"),
    [
        (50, 100, 1),
        (150, 100, 2),
        (250, 100, 3),
        (125, 100, 1),
        (125000, 4500, 56250),
        (99999, 3333, 33330),
    ],
)
def test_offer_total_rounds_half_up(balance, bp, total):
    # ENGINE.md 1: S = round_half_up(bp/10000 x balance). Banker's rounding would give 0, 2, 2.
    got = offer_total_cents(Offer("c", balance, balance, bp))
    assert got == total, f"{bp} bp of {balance} cents: got {got}, want {total}"


def test_program_fee_uses_the_original_balance():
    # ENGINE.md 1: F = round_half_up(fee_bp/10000 x original balance)
    got = program_fee_cents(Offer("c", 125000, 160000, 4500), make_rules(program_fee_bp=1800))
    assert got == 28800, f"18% of $1,600 is $288, got {got}"


def test_cadence_stops_at_the_last_draft():
    # ENGINE.md 1: monthly cadence up to the end of the savings plan; default start = end of first
    # draft's month
    p = problem_for(LADDER, make_rules(), 50000)
    assert p.cadence == [JAN31, FEB28, MAR31], f"cadence {p.cadence}"


def test_exact_affordability_edge_without_fees():
    # ENGINE.md 1: balance never below zero. $400 is all the money by March 31.
    assert ladder(8000).feasible, "80% of $500 is exactly the $400 available"
    assert not ladder(8100).feasible, "81% is $405, $5 more than the client has"


def test_bank_fee_is_charged_per_payment_date():
    # ENGINE.md 1: each payment date also takes the bank fee. Three payments at $5: at most $385.
    assert ladder(7700, bank_fee_cents=500).feasible, "$385 + 3 x $5 = $400 fits"
    assert not ladder(7800, bank_fee_cents=500).feasible, "$390 + 3 x $5 = $405 does not fit"


def test_program_fee_must_also_fit():
    # ENGINE.md 1: the program fee F is collected by t_M. F = $50, so at most $350 for the creditor.
    assert ladder(7000, program_fee_bp=1000).feasible, "$350 + $50 = $400 fits"
    assert not ladder(7100, program_fee_bp=1000).feasible, "$355 + $50 = $405 does not fit"


def test_rescue_amounts_by_hand():
    # ENGINE.md 1 Part 2: $5 short at 81%. One lump of $5, or $1.67 on each of the 3 drafts that
    # land in time.
    funds = ladder(8100).additional_funds
    assert funds.lump_sum.amount_cents == 500, f"lump {funds.lump_sum}"
    assert funds.lump_sum.date == MAR31, (
        f"the plan first breaks on March 31, got {funds.lump_sum.date}"
    )
    assert funds.monthly_increment.amount_cents == 167, f"increase {funds.monthly_increment}"


def one_date(balance, draft):
    return make_client(balance, [draft, draft])  # one payment date: January 31


@pytest.mark.parametrize(("balance", "lump", "ok"), [(6999, 13000, True), (6998, 13001, False)])
def test_lump_guardrail_is_65_percent_of_the_offer(balance, lump, ok):
    # ENGINE.md 1 Part 2: lump at most 65% of S. S = $200, so the limit is $130.00.
    got = evaluate(
        problem_for(one_date(balance, 1), make_rules(), 20000), 10000
    ).additional_funds.lump_sum
    assert (got.amount_cents, got.within_guardrail) == (lump, ok), f"{got}"


@pytest.mark.parametrize(
    ("balance", "draft", "total", "inc", "ok"),
    [
        (9999, 1, 20000, 10000, True),
        (9998, 1, 20000, 10001, False),  # floor of $100
        (10000, 100000, 150000, 40000, True),
        (9999, 100000, 150000, 40001, False),
    ],
)  # 40% of $1,000
def test_increment_guardrail(balance, draft, total, inc, ok):
    # ENGINE.md 1 Part 2: increase at most the greater of $100 and 40% of the draft
    got = evaluate(problem_for(one_date(balance, draft), make_rules(), total), 10000)
    got = got.additional_funds.monthly_increment
    assert (got.amount_cents, got.within_guardrail) == (inc, ok), f"{got}"


def test_even_rules_split_as_equally_as_possible():
    # ENGINE.md 1: even rules mean the as-equal-as-possible split. 1.00 over 3 = 33, 33, 34.
    client = make_client(0, [40, 40, 40, 40])
    vec = engine_vector(evaluate(problem_for(client, make_rules(even_pays=True), 100), 10000))
    assert vec == (33, 33, 34), f"$1.00 with 40, 80, 120 cents available: {vec}"


def test_token_limit_makes_a_higher_price_fit_where_a_lower_one_fails():
    # ENGINE.md 1 (floor + 1 cent beyond the token limit) and DESIGN ADR 5 (not monotone).
    # 10 cents on the first date, 50 by the second. 20 = 10 + 10 is two token payments (limit 1);
    # 21 = 10 + 11 is legal.
    client = make_client(0, [10, 40, 1])
    p = problem_for(client, make_rules(min_payment_cents=10, max_token_pays=1), 100)
    assert not is_feasible(p, 2000), "20 cents needs two payments at the bare minimum"
    assert is_feasible(p, 2100), "21 cents = 10 + 11"
    assert engine_vector(evaluate(p, 2100)) == (10, 11)


def test_tier_raises_the_floor_from_its_payment_on():
    # ENGINE.md 1: tiers, from payment i on at least m. First date holds 10 cents, so k = 2 is
    # needed.
    client = make_client(0, [10, 40, 1])
    p = problem_for(client, make_rules(min_payment_cents=10, min_payment_tiers=[(2, 15)]), 100)
    assert not is_feasible(p, 2400), "24 = 10 + 14 breaks the 15-cent tier"
    assert engine_vector(evaluate(p, 2500)) == (10, 15)


def test_segment_limit_and_balloon():
    # ENGINE.md 1: at most max_segments amounts unless balloon rules allow a larger last payment.
    # 10, 25 and 100 cents are there by each date; 100 = 10 + 15 + 75 needs three amounts.
    client = make_client(0, [10, 15, 75, 1])
    tiers = dict(min_payment_cents=10, min_payment_tiers=[(2, 15)])
    assert not is_feasible(problem_for(client, make_rules(max_segments=2, **tiers), 100), 10000)
    for over in ({"max_segments": 3}, {"max_segments": 1, "is_ballooning_allowed": True}):
        p = problem_for(client, make_rules(**tiers, **over), 100)
        assert engine_vector(evaluate(p, 10000)) == (10, 15, 75), f"{over}"


def test_payment_count_is_capped_by_the_rule():
    # ENGINE.md 1: k <= the payment cap. Two payments reach only $300 by February 28.
    assert ladder(6000, max_payments=2).feasible, "$300 in two payments fits"
    assert not ladder(6100, max_payments=2).feasible, "$305 needs a third payment"


def test_fee_first_and_client_first_choose_the_plans_the_keys_say():
    # ENGINE.md 4. $200 even, F = $50. k=1 leaves $0 in January (fee waits). k=2 leaves $100, $100,
    # $200, so all $50 is taken on January 31: the fee-first winner. k=3 keeps the lowest balance
    # highest (133.34 - 50 against 100 - 50): the client-first winner.
    fee = ladder(4000, even_pays=True, program_fee_bp=1000)
    assert engine_vector(fee) == (10000, 10000)
    assert fee.schedule[0].program_fee_cents == 5000, (
        "front-loaded: the whole fee on the first date"
    )
    kind = ladder(4000, "client_first", even_pays=True, program_fee_bp=1000)
    assert engine_vector(kind) == (6666, 6667, 6667)


def test_proportional_fee_by_hand():
    # ENGINE.md 4 fee policy: floor(F x P_j / S). Two $100 payments: $25 then $25.
    res = ladder(4000, policy="proportional", even_pays=True, program_fee_bp=1000)
    got = [(r.creditor_payment_cents, r.program_fee_cents) for r in res.schedule]
    assert got == [(10000, 2500), (10000, 2500)], f"{got}"


def test_cushion_is_soft():
    # ENGINE.md 4 minimum client cushion: kept when some plan can, else the best plan without it.
    kept = ladder(4000, cushion=10000)
    assert kept.feasible and kept.cushion_kept is True, (
        "$200 of $400 leaves at least $100 throughout"
    )
    lost = ladder(8000, cushion=10000)
    assert lost.feasible and lost.cushion_kept is False, (
        "80% uses every cent, so the cushion gives way"
    )
    assert ladder(4000).cushion_kept is None, "no cushion set"


def test_debit_before_the_first_payment_blocks_every_price():
    # ENGINE.md 2: feasible only if the pre-window minimum is at least zero.
    client = make_client(100, [1000] * 4, debits=[(date(2026, 1, 5), 250)])
    res = evaluate(problem_for(client, make_rules(), 1000), 1000)
    assert not res.feasible
    assert res.additional_funds.lump_sum.amount_cents == 150, "$1.50 short on January 5"
    assert res.additional_funds.lump_sum.date == date(2026, 1, 5)


def test_evaluate_offer_agrees_with_the_problem_api_and_validates():
    # ENGINE.md 1 table: evaluate_offer is the take-home API, fee_first + front_loaded.
    rules = make_rules(min_payment_cents=1000, program_fee_bp=1000, bank_fee_cents=500)
    res = evaluate_offer(LADDER, Offer("c", 50000, 50000, 5000), rules)
    direct = evaluate(problem_for(LADDER, rules, 50000), 5000)
    assert res.schedule == direct.schedule
    assert validate(res.schedule, LADDER, 25000, 5000, rules, JAN31) == []
