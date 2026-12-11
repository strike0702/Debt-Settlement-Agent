"""Prefix-cap identity: per-candidate simulation == base simulation minus prefix debits.

For every vector of the search's family (``Search.pinned`` and ``Search.boxed``, no
pruning) on every golden-corpus input (all 1305 offers, including each scenario at all
100 bp), the shortcut
``simulate.apply_payments(base, ...)`` must equal a full ``simulate`` replay:
same balances on every date, same window minima, same pre-window minimum. It also
checks the identity explicitly: ``balance(d) = base(d) - P_min(j,k) - bf*min(j,k)``.
This is the fact ``problem.py`` documents and engine v2's exact search relies on.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from feasibility.problem import Problem, build_problem
from feasibility.search import Search
from feasibility.simulate import simulate
from tests.engine import gen_cases
from tests.engine.golden.build_golden import GOLDEN, expand
from tests.engine.sharding import assert_partition, param_values, shard

RECORDS = [json.loads(line) for line in GOLDEN.read_text().splitlines() if line]


def _problem(case: dict) -> tuple[Problem, int]:
    client, offer, rules = gen_cases.case_to_objects(case)
    problem = build_problem(
        client,
        rules,
        offer.first_payment_date,
        creditor_balance_cents=offer.creditor_balance_cents,
        original_balance_cents=offer.original_balance_cents,
    )
    return problem, problem.offer_total(offer.settlement_bp)


def family_vectors(search: Search) -> list[tuple[int, ...]]:
    """Every vector of both search stages for k = 1..k_max, without pruning."""
    out: list[tuple[int, ...]] = []
    for k in range(1, search.k_max + 1):
        out += search.pinned(k, lambda _: False)
        out += search.boxed(k, lambda _: False)
    return out


def _window_index(cadence: list[date], d: date) -> int:
    return sum(1 for t in cadence if t <= d)


def _vectors(record: dict) -> list[tuple[dict, tuple[int, ...]]]:
    """Every (case, vector) pair the identity is checked on for one corpus record."""
    out = []
    for case in expand(record):
        problem, S = _problem(case)
        if problem.k_max:
            out += [(case, vec) for vec in family_vectors(Search(problem, S))]
    return out


# Two records hold half of all vectors; they run in shards, the rest whole.
SHARDS = {"r55_0317": 10, "r55_0158": 3}
PARAMS = [(r, k, SHARDS.get(r["id"], 1)) for r in RECORDS for k in range(SHARDS.get(r["id"], 1))]


def _param_id(param: tuple[dict, int, int]) -> str:
    record, k, n = param
    return record["id"] if n == 1 else f"{record['id']}-{k}of{n}"


@pytest.mark.parametrize("param", PARAMS, ids=_param_id)
def test_prefix_cap_identity(param: tuple[dict, int, int]) -> None:
    record, shard_k, n = param
    last: dict | None = None
    for case, vec in shard(_vectors(record), shard_k, n):
        if case is not last:
            problem, _ = _problem(case)
            last = case
        cadence = problem.cadence
        bf = problem.rules.bank_fee_cents
        full = simulate(problem.client, list(zip(cadence, vec)), cadence, bf)
        fast = problem.simulate_vector(vec)
        assert fast == full, (case["id"], vec)
        prefix = [0]
        for p in vec:
            prefix.append(prefix[-1] + p)
        for d, bal in full.balances.items():
            j = min(_window_index(cadence, d), len(vec))
            assert bal == problem.base.balances[d] - prefix[j] - bf * j
        for j in range(1, problem.M + 1):
            jk = min(j, len(vec))
            assert full.w[j] == problem.base_w[j] - prefix[jk] - bf * jk
        assert full.pre_min == problem.pre_min


def test_prefix_cap_covered_many_candidates() -> None:
    """Guard against a silently empty sweep, on any worker and in any order.

    Counts the pairs the parametrized test iterates over, instead of reading a tally
    that test leaves behind (xdist spreads its cases over several processes).
    """
    assert sum(len(_vectors(r)) for r in RECORDS) > 10_000


def test_prefix_cap_shards_cover_every_vector_once() -> None:
    params = param_values(test_prefix_cap_identity, "param")
    assert {r["id"] for r, _, _ in params} == {r["id"] for r in RECORDS}
    for record in RECORDS:
        mine = [(k, n) for r, k, n in params if r["id"] == record["id"]]
        if record["id"] not in SHARDS:
            assert mine == [(0, 1)]
            continue
        ids = [str(i) for i in range(len(_vectors(record)))]
        assert_partition(ids, [shard(ids, k, n) for k, n in mine])
