"""Engine against an independent brute force on small seeded cases (spec/ENGINE.md sections 1, 3,
4)."""

from __future__ import annotations

from functools import lru_cache

import pytest

from app.adapter.validator import validate
from feasibility.engine import is_feasible
from tests.blackbox.bb_oracle import (
    Case,
    engine_phi,
    engine_vector,
    problem_for,
    random_cases,
    replay,
    run_engine,
)

N = 350


@lru_cache(maxsize=1)
def cases():
    return [(args, Case(*args)) for args in random_cases(20261212, N)]


def feasible_cases():
    return [(a, c) for a, c in cases() if c.plans()]


def test_feasibility_matches_every_legal_plan():
    # ENGINE.md 4 exactness table: feasibility is exact over every legal vector
    n_yes = 0
    for args, case in cases():
        want = bool(case.plans())
        n_yes += want
        assert run_engine(*args).feasible == want, f"evaluate disagrees, want {want}: {args}"
        assert is_feasible(problem_for(*args[:4]), args[4]) == want, (
            f"is_feasible disagrees: {args}"
        )
    assert 60 < n_yes < N - 60, f"the sample should hold both kinds, {n_yes} feasible of {N}"


MODES = [(o, p) for o in ("fee_first", "client_first") for p in ("front_loaded", "proportional")]


@pytest.mark.parametrize(("objective", "policy"), MODES)
def test_every_schedule_is_legal(objective, policy):
    # ENGINE.md 1 (legal plan) and 4 (proportional): validator plus our own replay, every mode
    for args, case in feasible_cases():
        res = run_engine(*args, objective, fee_policy=policy)
        vec = engine_vector(res)
        assert sum(vec) == case.S, f"payments {vec} do not sum to {case.S}: {args}"
        assert vec in case.vectors, f"{vec} is not a legal plan: {args}"
        assert sum(r.program_fee_cents for r in res.schedule) == case.F, (
            f"fee not collected in full: {args}"
        )
        assert min(replay(args[0], res).values()) >= 0, f"overdraft: {args}"
        bad = validate(
            res.schedule, args[0], case.S, case.F, args[1], case.dates[0], fee_policy=policy
        )
        assert bad == [], f"validator: {bad} for {args}"


def test_fee_first_collects_the_fee_as_early_as_any_plan():
    # ENGINE.md 4 table: fee timing is exact for fee_first + front_loaded, also after the cliff pass
    for args, case in feasible_cases():
        best = max(case.phi(v) for v in case.plans())
        assert engine_phi(run_engine(*args), case.dates) == best, f"fee timing, best {best}: {args}"


def test_client_first_key_is_exact():
    # ENGINE.md 4 table: cushion, then smallest largest payment, then fee timing, then fewer
    # payments
    for args, case in feasible_cases():
        vec = engine_vector(run_engine(*args, "client_first"))

        def key(v, case=case):
            return (case.cushion(v), -max(v), case.phi(v), -len(v))

        best = max(key(v) for v in case.plans())
        assert key(vec) == best, f"{vec} scores {key(vec)}, best {best}: {args}"


def test_lump_sum_is_the_smallest_that_works():
    # ENGINE.md 1 Part 2 and 3 ("Rescue is exact")
    seen = 0
    for args, case in cases():
        if case.plans() or not case.vectors:
            continue
        seen += 1
        got = run_engine(*args).additional_funds.lump_sum.amount_cents
        assert got == case.min_lump(), f"lump {got}, want {case.min_lump()}: {args}"
    assert seen > 40, f"only {seen} infeasible cases"


def test_monthly_increase_is_the_smallest_that_works():
    # ENGINE.md 1 Part 2: smallest uniform increase to every future draft
    from dataclasses import replace

    seen = 0
    for (client, rules, bal, orig, bp), case in cases():
        if case.plans() or not case.vectors or case.pre < 0:
            continue
        x = run_engine(client, rules, bal, orig, bp).additional_funds.monthly_increment.amount_cents

        def with_extra(extra, client=client, rest=(rules, bal, orig, bp)):
            ledger = [
                replace(e, amount_cents=e.amount_cents + extra) if e.type == "credit" else e
                for e in client.ledger
            ]
            return bool(Case(replace(client, ledger=ledger), *rest).plans())

        seen += 1
        assert with_extra(x), f"+{x} per draft is not enough: {client} {rules} {bp}"
        assert not with_extra(x - 1), f"+{x - 1} per draft is already enough: {client} {rules} {bp}"
    assert seen > 40, f"only {seen} cases"


def test_soft_cushion_contract():
    # ENGINE.md 4 minimum client cushion: kept exactly when some plan keeps it, never changes
    # affordability
    kept = lost = 0
    for args, case in cases():
        if args[0].current_balance_cents < 5:
            continue  # SPEC GAP 1: does today's balance, before any ledger event, count?
        res = run_engine(*args, min_cushion_cents=5)
        assert res.feasible == bool(case.plans()), f"the cushion changed affordability: {args}"
        if not res.feasible:
            assert res.cushion_kept is None
            continue
        want = bool(case.plans(5))
        assert res.cushion_kept is want, f"cushion_kept {res.cushion_kept}, want {want}: {args}"
        low = min(replay(args[0], res).values())
        assert not want or low >= 5, f"said kept, but the balance falls to {low}: {args}"
        kept, lost = kept + want, lost + (not want)
    assert kept > 20 and lost > 20, f"kept {kept}, lost {lost}"


def test_rescue_does_not_depend_on_mode_or_cushion():
    # ENGINE.md 4: L* and X* do not depend on the policy, the objective or the cushion
    for args, case in cases():
        if case.plans() or not case.vectors:
            continue
        base = run_engine(*args).additional_funds
        for objective, policy in MODES[1:]:
            other = run_engine(
                *args, objective, fee_policy=policy, min_cushion_cents=7
            ).additional_funds
            assert other == base, f"{objective}/{policy}: {other} != {base}"


def test_more_savings_never_break_a_plan():
    # ENGINE.md 2: every money rule is a cap that only loosens with more money
    from dataclasses import replace

    for (client, *rest), _ in feasible_cases():
        richer = replace(client, current_balance_cents=client.current_balance_cents + 3)
        assert run_engine(richer, *rest).feasible, (
            f"3 cents more made it infeasible: {client} {rest}"
        )
