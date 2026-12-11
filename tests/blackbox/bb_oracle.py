"""Independent brute force for small engine cases, written from spec/ENGINE.md section 1 only.

Nothing here imports the engine's search, shapes or scoring.
"""

from __future__ import annotations

import calendar
import random
from datetime import date, timedelta

from feasibility.engine import build_problem, evaluate
from feasibility.models import Client, CreditorRules, LedgerEntry

JAN1 = date(2026, 1, 1)


def eom(y, m):
    return date(y, m, calendar.monthrange(y, m)[1])


def make_client(balance, drafts, debits=(), as_of=JAN1, draft_amount=None):
    """``drafts`` fall on the 15th of Jan, Feb, ... 2026; ``debits`` are (date, cents)."""
    ledger = [
        LedgerEntry(date=date(2026, i + 1, 15), amount_cents=a, type="credit")
        for i, a in enumerate(drafts)
    ]
    ledger += [LedgerEntry(date=d, amount_cents=a, type="debit") for d, a in debits]
    return Client(
        draft_amount_cents=drafts[0] if draft_amount is None else draft_amount,
        draft_day=15,
        first_draft_date=date(2026, 1, 15),
        last_draft_date=date(2026, len(drafts), 15),
        as_of_date=as_of,
        current_balance_cents=balance,
        ledger=ledger,
    )


def make_rules(**kw):
    base = dict(
        max_terms=12,
        max_payments=12,
        min_payment_cents=1,
        max_token_pays=12,
        min_payment_tiers=[],
        even_pays=False,
        is_ballooning_allowed=False,
        max_segments=2,
        bank_fee_cents=0,
        program_fee_bp=0,
    )
    base.update(kw)
    return CreditorRules(**base)


def problem_for(client, rules, balance, original=None, fpd=None, **kw):
    return build_problem(
        client,
        rules,
        fpd,
        creditor_balance_cents=balance,
        original_balance_cents=balance if original is None else original,
        **kw,
    )


def half_up(bp, cents):
    return (bp * cents * 2 + 10000) // 20000


def cadence(client):
    """Month ends from the first draft's month, none after the last draft."""
    out, y, m = [], client.first_draft_date.year, client.first_draft_date.month
    while eom(y, m) <= client.last_draft_date:
        out.append(eom(y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def daily(client, outflows=None, start_extra=0, draft_extra=0):
    """End-of-day balance for every day, through a month past the last draft."""
    outflows = outflows or {}
    bal, out, d = client.current_balance_cents + start_extra, {}, client.as_of_date
    moves: dict[date, int] = {}
    for e in client.ledger:
        amt = e.amount_cents + draft_extra if e.type == "credit" else -e.amount_cents
        moves[e.date] = moves.get(e.date, 0) + amt
    while d <= client.last_draft_date + timedelta(days=31):
        bal += moves.get(d, 0) - outflows.get(d, 0)
        out[d] = bal
        d += timedelta(days=1)
    return out


def floor_at(rules, i):
    f = rules.min_payment_cents + (1 if i > rules.max_token_pays else 0)
    return max([f] + [m for start, m in rules.min_payment_tiers if i >= start])


def legal_vectors(rules, S, M):
    cap = min(rules.max_payments, rules.max_terms, M)
    for k in range(1, cap + 1):
        fl = [floor_at(rules, i) for i in range(1, k + 1)]
        if rules.even_pays:
            q, r = divmod(S, k)
            v = tuple([q] * (k - r) + [q + 1] * r)
            if all(a >= b for a, b in zip(v, fl, strict=True)):
                yield v
            continue

        def rec(i, prev, left, acc):
            lo = max(prev, fl[i])
            if i == k - 1:
                if left >= lo:
                    yield (*acc, left)
                return
            for x in range(lo, left // (k - i) + 1):
                yield from rec(i + 1, x, left - x, (*acc, x))

        for v in rec(0, 0, S, ()):
            if rules.is_ballooning_allowed or len(set(v)) <= rules.max_segments:
                yield v


class Case:
    """Every legal plan of one small case with its windows, fee timing and rescue amounts."""

    def __init__(self, client, rules, balance, original, bp):
        self.client, self.rules = client, rules
        self.S, self.F = half_up(bp, balance), half_up(rules.program_fee_bp, original)
        self.dates = cadence(client)
        self.M = len(self.dates)
        base = daily(client)
        t = self.dates
        self.pre = min([b for d, b in base.items() if d < t[0]], default=10**9)
        ends = [*t[1:], date.max]
        self.base_w = [
            min(b for d, b in base.items() if t[j] <= d < ends[j]) for j in range(self.M)
        ]
        self.vectors = list(legal_vectors(rules, self.S, self.M))

    def windows(self, v):
        bf, out, P = self.rules.bank_fee_cents, [], 0
        for j in range(self.M):
            if j < len(v):
                P += v[j] + bf
            out.append(self.base_w[j] - P)
        return out

    def feasible(self, v, b=0):
        w = self.windows(v)
        return self.pre >= b and min(w) >= b and w[-1] - b >= self.F

    def phi(self, v):
        w = self.windows(v)
        return tuple(min(self.F, min(w[j:])) for j in range(self.M))

    def cushion(self, v):
        return min(self.windows(v)) - self.F

    def plans(self, b=0):
        return [v for v in self.vectors if self.feasible(v, b)]

    def min_lump(self):
        return min(
            max(0, -self.pre, -min(self.windows(v)), self.F - self.windows(v)[-1])
            for v in self.vectors
        )


def engine_vector(result):
    return tuple(r.creditor_payment_cents for r in result.schedule if r.creditor_payment_cents)


def engine_phi(result, dates):
    return tuple(sum(r.program_fee_cents for r in result.schedule if r.date <= d) for d in dates)


def replay(client, result):
    """Daily balances with every outflow of the engine's schedule."""
    out: dict[date, int] = {}
    for r in result.schedule:
        out[r.date] = (
            out.get(r.date, 0) + r.creditor_payment_cents + r.program_fee_cents + r.bank_fee_cents
        )
    return daily(client, out)


def random_case(rng):
    n = rng.randint(2, 6)
    draft = rng.randint(3, 16)
    debits = [
        (date(2026, rng.randint(1, n), rng.choice([5, 20])), rng.randint(1, 12))
        for _ in range(rng.choice([0, 0, 1]))
    ]
    client = make_client(rng.randint(0, 25), [draft] * n, debits)
    kind = rng.choice(["even", "balloon", "stairs", "stairs"])
    lo = rng.randint(1, 6)
    tiers = [(rng.randint(2, 4), lo + rng.randint(1, 5))] if rng.random() < 0.4 else []
    rules = make_rules(
        max_terms=rng.randint(2, 6),
        max_payments=rng.randint(1, 6),
        min_payment_cents=lo,
        max_token_pays=rng.randint(0, 6),
        min_payment_tiers=tiers,
        even_pays=kind == "even",
        is_ballooning_allowed=kind == "balloon",
        max_segments=rng.randint(1, 4),
        bank_fee_cents=rng.choice([0, 0, 1, 2]),
        program_fee_bp=rng.choice([0, 1000, 2000]),
    )
    balance = rng.randint(30, 70)
    return client, rules, balance, balance + rng.randint(0, 20), rng.randrange(1000, 10001, 100)


def random_cases(seed, n):
    rng = random.Random(seed)
    return [random_case(rng) for _ in range(n)]


def run_engine(client, rules, balance, original, bp, objective="fee_first", **kw):
    return evaluate(problem_for(client, rules, balance, original, **kw), bp, objective)
