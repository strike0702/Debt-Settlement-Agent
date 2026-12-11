"""Why a price does not fit, and what-if on terms (spec/ENGINE.md section 5)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from feasibility.engine import evaluate, is_feasible
from feasibility.explain import explain
from feasibility.models import LedgerEntry
from feasibility.whatif import FIELDS, TermChange, unlocking_changes, what_if
from tests.blackbox.bb_oracle import Case, make_client, make_rules, problem_for, random_cases

LADDER = make_client(10000, [10000] * 4)
GRID = range(100, 10001, 100)


def ladder(fpd=None, **rules):
    return problem_for(LADDER, make_rules(**{"min_payment_cents": 1000, **rules}), 50000, fpd=fpd)


def test_explain_is_none_when_a_plan_exists():
    # ENGINE.md 5: None when a plan exists
    assert explain(ladder(), 8000) is None


@pytest.mark.parametrize(
    ("bp", "rules", "reason", "short"),
    [
        (100, {}, "floors", 500),  # $5 offer, $10 minimum
        (8100, {}, "cash_short", 500),  # $405 against $400
        (7100, {"program_fee_bp": 1000}, "fee_short", 500),
    ],
)  # $355 + $50 fee against $400
def test_reason_and_shortfall_by_hand(bp, rules, reason, short):
    # ENGINE.md 5 reason table
    got = explain(ladder(**rules), bp)
    assert (got.reason, got.shortfall_cents) == (reason, short), f"{got}"


def test_horizon_reason():
    # ENGINE.md 5: no payment date fits before the savings plan ends; no shortfall
    got = explain(ladder(fpd=date(2026, 4, 30)), 3000)
    assert (got.reason, got.shortfall_cents) == ("horizon", None), f"{got}"


def test_segments_reason_by_hand():
    # ENGINE.md 5: no plan fits, but one with one more amount would. 101 cents in equal payments
    # with 60 then 120 cents available: 101 is odd, so two equal payments are impossible; 50 + 51
    # needs 2 amounts.
    p = problem_for(make_client(0, [60, 60, 1]), make_rules(max_segments=1), 101)
    got = explain(p, 10000)
    assert (got.reason, got.shortfall_cents, got.closest_k) == ("segments", 41, 1), f"{got}"
    assert what_if(p, TermChange("max_segments", 2)).fits(10000)


def test_shortfall_on_the_binding_date_is_exact():
    # ENGINE.md 5: adding the shortfall on the binding date is feasible; one cent less from the
    # start is not
    seen = 0
    for client, rules, bal, orig, bp in random_cases(77, 250):
        got = explain(problem_for(client, rules, bal, orig), bp)
        case = Case(client, rules, bal, orig, bp)
        assert (got is None) == bool(case.plans()), f"explain {got} disagrees with brute force"
        if got is None or got.reason not in ("cash_short", "fee_short", "segments"):
            continue
        seen += 1
        credit = LedgerEntry(got.binding_date, got.shortfall_cents, "credit")
        fixed = replace(client, ledger=[*client.ledger, credit])
        assert Case(fixed, rules, bal, orig, bp).plans(), (
            f"{got} does not fix {client} {rules} {bp}"
        )
        less = replace(
            client, current_balance_cents=client.current_balance_cents + got.shortfall_cents - 1
        )
        assert not Case(less, rules, bal, orig, bp).plans(), f"{got} is not minimal"
    assert seen > 30, f"only {seen} cases"


CHANGES = [
    ("min_payment_cents", 2500),
    ("max_payments", 2),
    ("payment_structure", "even"),
    ("payment_structure", "balloon"),
    ("max_segments", 1),
    ("first_payment_date", date(2026, 2, 28)),
]
RULE_KW = {
    "min_payment_cents": {"min_payment_cents": 2500},
    "max_payments": {"max_payments": 2},
    "even": {"even_pays": True},
    "balloon": {"is_ballooning_allowed": True},
    "max_segments": {"max_segments": 1},
}


@pytest.mark.parametrize(("field", "value"), CHANGES)
def test_what_if_equals_a_fresh_problem(field, value):
    # ENGINE.md 5: what_if answers whether each price fits under one changed term, and its highest
    # price
    if field == "first_payment_date":
        fresh = ladder(fpd=value)
    else:
        fresh = ladder(**RULE_KW.get(field, RULE_KW.get(value)))
    got = what_if(ladder(), TermChange(field, value))
    want = [bp for bp in GRID if is_feasible(fresh, bp)]
    assert got.feasible_bps == want, (
        f"{field}={value}: differs at {set(want) ^ set(got.feasible_bps)}"
    )
    assert got.max_bp == max(want)


def test_what_if_leaves_the_problem_unchanged():
    # ENGINE.md 5: the Problem is shared between questions, so asking must not change it
    p = ladder(max_payments=2)
    before = [is_feasible(p, bp) for bp in GRID]
    assert what_if(p, TermChange("max_payments", 3)).max_bp == 8000
    unlocking_changes(p, 7000)
    assert [is_feasible(p, bp) for bp in GRID] == before


def test_unlocking_changes_list_only_single_changes_that_work():
    # ENGINE.md 5: the single changes under which the ask fits, in the agent's order, closest first,
    # never the current value. Two payments reach $300; 70% is $350.
    p = ladder(max_payments=2)
    found = unlocking_changes(p, 7000)
    assert found, "a third payment makes 70% fit"
    order = [FIELDS.index(w.change.field) for w in found]
    assert order == sorted(order), f"order {[w.change.field for w in found]}"
    for w in found:
        assert w.fits(7000), f"{w.change} does not unlock 70%"
    counts = [w.change.value for w in found if w.change.field == "max_payments"]
    assert counts[0] == 3 and 2 not in counts, f"closest payment count first: {counts}"


def test_unlocking_by_lower_minimum_is_closest_first():
    # ENGINE.md 5. 80% is $400, which needs three payments (two reach $300). Three payments of at
    # least $150 cost $450, of $140 cost $420; $130 is the first $10 step that fits ($390).
    p = ladder(min_payment_cents=15000)
    assert not is_feasible(p, 8000), "three payments of $150 cost more than $400"
    mins = [
        w.change.value for w in unlocking_changes(p, 8000) if w.change.field == "min_payment_cents"
    ]
    assert mins and mins == sorted(mins, reverse=True), f"closest (highest) minimum first: {mins}"
    assert mins[0] == 13000, f"$140 x 3 is too much, $130 x 3 fits: {mins}"


def test_infeasible_result_has_no_schedule():
    # ENGINE.md 1: Part 1 returns a plan, Part 2 the rescue amounts; never both
    for bp in (7900, 8100):
        res = evaluate(ladder(), bp)
        assert (res.schedule is not None) == res.feasible
        assert (res.additional_funds is not None) == (not res.feasible)
