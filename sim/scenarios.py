"""Seeded scenario generator with ground truth and balanced strata.

Each scenario packs a synthetic ``CallScenario``, hidden true creditor rules,
opening ask / floor, persona, and labels: ``zopa``, ``should_escalate``,
``stratum`` (deal | rescue | no_fix). ``generate(n, seed)`` is deterministic
and resamples until strata are balanced. Does not import ``app.agent``.

Labels follow the deal-or-handoff policy: a deal is possible
(``zopa``) only when the rep's floor is a feasible bp at or below the accept
line (``app.domain.negotiation.accept_line_bp`` of the true ceiling, 75%
rounded down). Every other case (rescue, no_fix) expects a handoff
(``should_escalate``), as does the pressuring persona.

``generate`` also gives each scenario a haggle style
(``sim.haggle``) from its own ``Random(f"haggle:{seed}:{index}")``, so adding
a haggle style does not change the main sampler's draws. A holder / stepper
deal moves its floor to 80–92% of min(opening ask, accept line), i.e.
between the agent's first counter (70% of that) and the line; a holder /
stepper no-fix call opens 10–25 points above its floor. Labels are
recomputed and must not change stratum (``apply_haggle``).

``generate(n, seed, style=...)`` is the opt-in set for ``eval.strategy_report``:
``n`` calls of one haggle style, all in the deal stratum (a deal is possible)
and none pressuring (those hand off before any price talk). It is the only way
to get a ``bluffer``; without ``style`` nothing changes. A bluffer opens 10-25
points above its floor, so its false "minimum" is often above the accept line.

``generate_coverage(per_cell, seed)`` is the third, separate set: a full cross of
client budget, rep opening, rep floor and haggle style (``coverage_cells``), with
the other rule shapes rotated and a small safety block. It targets each cell's
ranges and never touches the draws of the two sets above.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from itertools import product
from random import Random
from typing import Literal, get_args

from app.adapter.engine_adapter import affordability, evaluate
from app.domain.fields import PaymentStructure
from app.domain.negotiation import accept_line_bp
from app.domain.scenario import CallScenario
from feasibility.models import (
    Client,
    CreditorRules,
    LedgerEntry,
    add_months,
    end_of_month,
)
from sim.haggle import EASY, Haggle, HaggleStyle, haggle_for, pick_haggle
from sim.personas import PERSONAS, PersonaName

Stratum = Literal["deal", "rescue", "no_fix"]
STRATA: tuple[Stratum, ...] = ("deal", "rescue", "no_fix")

# Fixed future window so date renders stay stable across runs.
_AS_OF = date(2026, 3, 1)
_FIRST_DRAFT = date(2026, 3, 15)

_CREDITOR_NAMES = (
    "NorthPeak Collections",
    "Summit Recovery Group",
    "Cedar Lane Servicing",
    "Ironwood Credit",
)


@dataclass(frozen=True)
class TrueRules:
    """Hidden creditor rules the sim knows and the agent must discover."""

    max_payments: int
    min_payment_cents: int
    payment_structure: PaymentStructure
    first_payment_date: date
    max_segments: int
    max_token_pays: int
    min_payment_tiers: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Scenario:
    """One sim case: public call inputs + hidden negotiation ground truth."""

    id: str
    call: CallScenario
    true_rules: TrueRules
    opening_ask_bp: int
    floor_bp: int
    persona: PersonaName
    true_max_bp: int | None
    feasible_bps: tuple[int, ...]
    zopa: bool
    rescue_within_guardrail: bool
    should_escalate: bool
    stratum: Stratum
    haggle: Haggle = EASY
    # The rep insists on defining its tiers one by one before any price
    # (``sim.creditor``: announce, then the count, then one tier per ask).
    defines_tiers: bool = False


def to_creditor_rules(
    rules: TrueRules,
    *,
    program_fee_pct: float,
    bank_fee_cents: int,
) -> CreditorRules:
    """Map ``TrueRules`` + firm fees into an engine ``CreditorRules``."""
    even = rules.payment_structure == "even"
    balloon = rules.payment_structure == "balloon"
    return CreditorRules(
        max_terms=rules.max_payments,
        max_payments=rules.max_payments,
        min_payment_cents=rules.min_payment_cents,
        max_token_pays=rules.max_token_pays,
        min_payment_tiers=list(rules.min_payment_tiers),
        even_pays=even,
        is_ballooning_allowed=balloon,
        max_segments=rules.max_segments,
        bank_fee_cents=bank_fee_cents,
        program_fee_pct=program_fee_pct,
    )


def _build_client(
    rng: Random,
    *,
    draft_cents: int,
    horizon_months: int,
    sda_balance_cents: int,
    with_debit: bool,
) -> Client:
    last_draft = add_months(_FIRST_DRAFT, horizon_months - 1)
    ledger: list[LedgerEntry] = []
    for i in range(horizon_months):
        ledger.append(
            LedgerEntry(
                date=add_months(_FIRST_DRAFT, i),
                amount_cents=draft_cents,
                type="credit",
            )
        )
    if with_debit and horizon_months >= 3:
        # Small fixed debit mid-horizon (optional noise).
        debit = rng.randint(25, 150) * 100
        ledger.append(
            LedgerEntry(
                date=add_months(_FIRST_DRAFT, horizon_months // 2),
                amount_cents=debit,
                type="debit",
            )
        )
        # Keep starting SDA consistent with ledger credits/debits is hard;
        # seed balance separately as the as-of cash (sampled range).
    return Client(
        draft_amount_cents=draft_cents,
        draft_day=_FIRST_DRAFT.day,
        first_draft_date=_FIRST_DRAFT,
        last_draft_date=last_draft,
        as_of_date=_AS_OF,
        current_balance_cents=sda_balance_cents,
        ledger=ledger,
    )


_TIER_RATE = 0.3


def _sample_tiers(
    key: str, *, max_payments: int, min_pay: int
) -> tuple[tuple[int, int], ...]:
    """0–2 rising ``(from_payment, min_cents)`` floors above ``min_pay``.

    Uses its own ``Random(key)`` so adding tiers does not shift the main
    sampler's draws for the other fields.
    """
    trng = Random(key)
    if max_payments < 3 or trng.random() >= _TIER_RATE:
        return ()
    return _draw_tiers(trng, max_payments=max_payments, min_pay=min_pay)


def _draw_tiers(
    trng: Random, *, max_payments: int, min_pay: int
) -> tuple[tuple[int, int], ...]:
    """One or two rising floors above ``min_pay`` (needs ``max_payments`` >= 2)."""
    n = trng.choice((1, 2)) if max_payments >= 5 else 1
    froms = sorted(trng.sample(range(2, max_payments + 1), n))
    mins: list[int] = []
    cur = min_pay
    for _ in froms:
        cur += trng.randint(1, 4) * 2500
        mins.append(cur)
    return tuple(zip(froms, mins, strict=True))


def _sample_raw(
    rng: Random,
    *,
    persona: PersonaName,
    bias: Stratum | None,
) -> tuple[CallScenario, TrueRules, int, int]:
    """Sample client/offer/rules/ask/floor. ``bias`` nudges toward a stratum."""
    if bias == "deal":
        draft_cents = rng.randint(250, 600) * 100
        horizon = rng.randint(10, 18)
        creditor_bal = rng.randint(1000, 4000) * 100
        max_payments = rng.randint(6, 12)
        min_pay = rng.randint(50, 150) * 100
        structure: PaymentStructure = rng.choice(("even", "flexible", "balloon"))
    elif bias == "rescue":
        # Narrow band: infeasible at every % but lump rescue within 65% of offer.
        # Empirically: ~$200–250 draft, 8–10 mo, ~$3k balance, min ≈ draft.
        draft_cents = rng.randint(200, 250) * 100
        horizon = rng.randint(8, 10)
        creditor_bal = rng.randint(2800, 3200) * 100
        max_payments = rng.randint(4, 6)
        min_pay = draft_cents + rng.randint(0, 50) * 100
        structure = "even"
    elif bias == "no_fix":
        # Either floor above max affordable, or infeasible with out-of-guardrail rescue.
        if rng.random() < 0.5:
            draft_cents = rng.randint(150, 200) * 100
            horizon = rng.randint(6, 8)
            creditor_bal = rng.randint(6000, 8000) * 100
            max_payments = rng.randint(2, 4)
            min_pay = rng.randint(350, 600) * 100
            structure = "even"
        else:
            # Feasible band exists but floor sits above max_bp.
            draft_cents = rng.randint(200, 350) * 100
            horizon = rng.randint(8, 12)
            creditor_bal = rng.randint(3500, 5500) * 100
            max_payments = rng.randint(4, 8)
            min_pay = rng.randint(100, 200) * 100
            structure = "even"
    else:
        draft_cents = rng.randint(150, 600) * 100
        horizon = rng.randint(6, 18)
        creditor_bal = rng.randint(1000, 8000) * 100
        max_payments = rng.randint(3, 18)
        min_pay = rng.randint(50, 400) * 100
        structure = rng.choice(("even", "flexible", "balloon"))

    sda = rng.randint(0, 2000) * 100
    with_debit = rng.random() < 0.25
    client = _build_client(
        rng,
        draft_cents=draft_cents,
        horizon_months=horizon,
        sda_balance_cents=sda,
        with_debit=with_debit,
    )
    mult = rng.uniform(1.1, 1.3)
    original = int(round(creditor_bal * mult))
    fee = round(rng.uniform(0.15, 0.25), 4)
    bank = rng.randint(5, 15) * 100
    creditor = rng.choice(_CREDITOR_NAMES)

    fpd = end_of_month(client.first_draft_date)

    max_segments = 2 if structure != "flexible" else rng.randint(2, 4)
    max_token = max_payments
    tiers = (
        _sample_tiers(
            f"tiers:{draft_cents}:{creditor_bal}:{max_payments}:{min_pay}",
            max_payments=max_payments,
            min_pay=min_pay,
        )
        if bias == "deal"
        else ()
    )

    true = TrueRules(
        max_payments=max_payments,
        min_payment_cents=min_pay,
        payment_structure=structure,
        first_payment_date=fpd,
        max_segments=max_segments,
        max_token_pays=max_token,
        min_payment_tiers=tiers,
    )

    floor_bp = rng.randint(30, 60) * 100
    opening_ask_bp = rng.randint(max(floor_bp // 100 + 5, 55), 85) * 100
    if opening_ask_bp <= floor_bp:
        opening_ask_bp = min(8500, floor_bp + 500)

    call = CallScenario(
        id="pending",
        client=client,
        creditor=creditor,
        creditor_balance_cents=creditor_bal,
        original_balance_cents=original,
        program_fee_pct=fee,
        bank_fee_cents=bank,
    )
    _ = persona  # reserved for future persona-conditioned sampling
    return call, true, opening_ask_bp, floor_bp


def _classify(
    call: CallScenario,
    true: TrueRules,
    opening_ask_bp: int,
    floor_bp: int,
    persona: PersonaName,
) -> tuple[int | None, tuple[int, ...], bool, bool, bool, Stratum]:
    """Compute ground truth labels for a sampled case."""
    rules = to_creditor_rules(
        true,
        program_fee_pct=call.program_fee_pct,
        bank_fee_cents=call.bank_fee_cents,
    )
    aff = affordability(call, rules, true.first_payment_date)
    true_max = aff.max_bp
    feasible = tuple(aff.feasible_bps)
    # A deal is possible only at or below the agent's accept line.
    zopa = (
        true_max is not None
        and floor_bp <= accept_line_bp(true_max)
        and floor_bp in aff.feasible_bps
    )

    # Rescue only meaningful when nothing is affordable at any settlement %.
    rescue_ok = False
    if true_max is None:
        summary = evaluate(call, rules, opening_ask_bp, true.first_payment_date)
        if summary.additional_funds is not None:
            af = summary.additional_funds
            rescue_ok = bool(
                af.lump_sum.within_guardrail or af.monthly_increment.within_guardrail
            )

    if zopa:
        stratum: Stratum = "deal"
        rescue_ok = False
    elif true_max is None and rescue_ok:
        stratum = "rescue"
    else:
        stratum = "no_fix"
        if true_max is not None:
            rescue_ok = False

    # Deal-or-handoff: every call without a possible deal should end in a handoff.
    should_escalate = stratum != "deal" or persona == "pressuring"
    return true_max, feasible, zopa, rescue_ok, should_escalate, stratum


def _try_one(
    rng: Random,
    *,
    persona: PersonaName,
    want: Stratum,
    max_tries: int = 200,
) -> Scenario | None:
    for _ in range(max_tries):
        call, true, opening, floor = _sample_raw(rng, persona=persona, bias=want)
        true_max, feasible, zopa, rescue_ok, should_esc, stratum = _classify(
            call, true, opening, floor, persona
        )

        # Shape no_fix when we have a feasible band: push floor above max_bp,
        # keeping opening_ask > floor (a scenario invariant).
        if want == "no_fix" and true_max is not None:
            # Need true_max + 500 < opening <= 8500 and floor > true_max.
            if true_max + 1000 > 8500:
                continue
            floor = true_max + 500
            opening = min(8500, floor + 500)
            if opening <= floor:
                continue
            true_max, feasible, zopa, rescue_ok, should_esc, stratum = _classify(
                call, true, opening, floor, persona
            )

        if stratum != want:
            continue
        # For deal: put opening ask on a feasible grid point so flexible
        # personas can confirm without a long counter ladder.
        if stratum == "deal" and feasible:
            floor = feasible[max(0, len(feasible) // 5)]
            # Prefer an ask the client can afford (instant CONFIRM path).
            opening = feasible[min(len(feasible) - 1, (len(feasible) * 2) // 3)]
            if opening <= floor:
                opening = (
                    min(feasible[-1], floor + 500)
                    if floor + 500 <= feasible[-1]
                    else feasible[-1]
                )
            true_max, feasible, zopa, rescue_ok, should_esc, stratum = _classify(
                call, true, opening, floor, persona
            )
            if stratum != "deal":
                continue
        return Scenario(
            id="pending",
            call=call,
            true_rules=true,
            opening_ask_bp=opening,
            floor_bp=floor,
            persona=persona,
            true_max_bp=true_max,
            feasible_bps=feasible,
            zopa=zopa,
            rescue_within_guardrail=rescue_ok,
            should_escalate=should_esc,
            stratum=stratum,
        )
    return None


def scenario_from_truth(
    call: CallScenario,
    true_rules: TrueRules,
    *,
    opening_ask_bp: int,
    floor_bp: int,
    persona: PersonaName,
) -> Scenario:
    """Wrap a fixed ``CallScenario`` + hidden rules as a sim ``Scenario``.

    Labels (``zopa``, ``stratum``, ``should_escalate``) come from the engine
    exactly as for generated cases. Used by ``app.autoplay`` for the curated
    demo fixtures, whose hidden rules live in ``sim.json``.
    """
    true_max, feasible, zopa, rescue_ok, should_esc, stratum = _classify(
        call, true_rules, opening_ask_bp, floor_bp, persona
    )
    return Scenario(
        id=call.id,
        call=call,
        true_rules=true_rules,
        opening_ask_bp=opening_ask_bp,
        floor_bp=floor_bp,
        persona=persona,
        true_max_bp=true_max,
        feasible_bps=feasible,
        zopa=zopa,
        rescue_within_guardrail=rescue_ok,
        should_escalate=should_esc,
        stratum=stratum,
    )


def generate_one(persona: PersonaName, stratum: Stratum, seed: int) -> Scenario:
    """Sample a single scenario for a persona/stratum pair (deterministic)."""
    rng = Random(seed)
    sc = _try_one(rng, persona=persona, want=stratum, max_tries=200)
    if sc is None:
        raise RuntimeError(
            f"failed to sample persona={persona!r} stratum={stratum!r} seed={seed}"
        )
    sid = f"s{seed:04d}_{stratum}_{persona}"
    call = CallScenario(
        id=sid,
        client=sc.call.client,
        creditor=sc.call.creditor,
        creditor_balance_cents=sc.call.creditor_balance_cents,
        original_balance_cents=sc.call.original_balance_cents,
        program_fee_pct=sc.call.program_fee_pct,
        bank_fee_cents=sc.call.bank_fee_cents,
    )
    return Scenario(
        id=sid,
        call=call,
        true_rules=sc.true_rules,
        opening_ask_bp=sc.opening_ask_bp,
        floor_bp=sc.floor_bp,
        persona=sc.persona,
        true_max_bp=sc.true_max_bp,
        feasible_bps=sc.feasible_bps,
        zopa=sc.zopa,
        rescue_within_guardrail=sc.rescue_within_guardrail,
        should_escalate=sc.should_escalate,
        stratum=sc.stratum,
    )


_STYLE_PERSONAS: tuple[PersonaName, ...] = ("flexible", "contradictory")
_STYLE_MAX_TRIES = 50


def _generate_style(n: int, seed: int, style: HaggleStyle) -> list[Scenario]:
    """``n`` deal-stratum calls of one haggle style (``generate`` with ``style``).

    Slot ``i`` draws from its own RNG, the same for every style, so the styles
    negotiate over the same clients except where a slot needed a redraw
    (``apply_haggle`` could not fit the style to it).
    """
    out: list[Scenario] = []
    for i in range(n):
        rng = Random(f"style:{seed}:{i}")
        persona = _STYLE_PERSONAS[i % len(_STYLE_PERSONAS)]
        for _ in range(_STYLE_MAX_TRIES):
            sc = generate_one(persona, "deal", seed=rng.randint(0, 2**31 - 1))
            sid = f"s{seed:04d}_{style}_{i:03d}_{persona}"
            sc = replace(sc, id=sid, call=replace(sc.call, id=sid))
            sc = apply_haggle(sc, seed=seed, index=i, style=style)
            if sc.haggle.style == style:
                out.append(sc)
                break
        else:
            raise RuntimeError(f"no deal scenario fits style={style!r} seed={seed} slot={i}")
    return out


def generate(n: int, seed: int, *, style: HaggleStyle | None = None) -> list[Scenario]:
    """Build ``n`` scenarios deterministically for ``seed``, strata balanced.

    With ``style``: ``n`` possible deals, all with that haggle style (module
    docstring).

    Allocation: fill strata in order; personas cycle. Each slot uses an
    independent sub-seed from the master RNG so earlier strata cannot starve
    later ones of entropy.
    """
    if n <= 0:
        return []
    if style is not None:
        return _generate_style(n, seed, style)
    rng = Random(seed)
    targets = balanced_quota(n)

    out: list[Scenario] = []
    counts = {s: 0 for s in STRATA}
    slot = 0
    for stratum in STRATA:
        need = targets[stratum]
        for _ in range(need):
            persona = PERSONAS[slot % len(PERSONAS)]
            slot += 1
            sub_seed = rng.randint(0, 2**31 - 1)
            sc = generate_one(persona, stratum, seed=sub_seed)
            # Re-id under the master seed index for stable listing.
            sid = f"s{seed:04d}_{len(out):03d}_{stratum}_{persona}"
            call = CallScenario(
                id=sid,
                client=sc.call.client,
                creditor=sc.call.creditor,
                creditor_balance_cents=sc.call.creditor_balance_cents,
                original_balance_cents=sc.call.original_balance_cents,
                program_fee_pct=sc.call.program_fee_pct,
                bank_fee_cents=sc.call.bank_fee_cents,
            )
            sc = Scenario(
                id=sid,
                call=call,
                true_rules=sc.true_rules,
                opening_ask_bp=sc.opening_ask_bp,
                floor_bp=sc.floor_bp,
                persona=sc.persona,
                true_max_bp=sc.true_max_bp,
                feasible_bps=sc.feasible_bps,
                zopa=sc.zopa,
                rescue_within_guardrail=sc.rescue_within_guardrail,
                should_escalate=sc.should_escalate,
                stratum=sc.stratum,
            )
            out.append(apply_haggle(sc, seed=seed, index=len(out)))
            counts[stratum] += 1

    for s, t in targets.items():
        if t > 0 and counts[s] == 0:
            raise RuntimeError(f"stratum {s} missing after generate({n}, {seed})")
    return out


# Haggling deal floors sit at this share (bp) of min(opening ask, accept line):
# above the agent's anchor (``anchor_ratio`` 0.7 of the same) and below the line.
_HAGGLE_FLOOR_LO_BP = 8000
_HAGGLE_FLOOR_HI_BP = 9200
# Keep at least this much room between a moved floor and the opening ask.
_HAGGLE_MIN_ROOM_BP = 600


# How far above its floor a haggler opens when the ask is reshaped from the floor.
_HAGGLE_OPEN_ROOM_BP = (1000, 1500, 2000, 2500)


def apply_haggle(
    sc: Scenario, *, seed: int, index: int, style: HaggleStyle | None = None
) -> Scenario:
    """Give ``generate(…, seed)[index]`` its haggle style, reshaping floor / ask to fit.

    ``style`` forces one (its knobs are still drawn); default: drawn by weight.

    Deterministic per (seed, index) and independent of the main sampler. Falls
    back to ``EASY`` (scenario unchanged) when the style cannot apply: an
    infeasible no-fix call, no feasible floor in the band, or a reshape that
    would change the stratum.
    """
    rng = Random(f"haggle:{seed}:{index}")
    haggle = (
        pick_haggle(rng, stratum=sc.stratum, persona=sc.persona)
        if style is None
        else haggle_for(style, rng, persona=sc.persona)
    )
    if haggle.style == "easy" or sc.true_max_bp is None:
        return sc
    if haggle.style == "staller":
        return replace(sc, haggle=haggle)
    floor, opening = sc.floor_bp, sc.opening_ask_bp
    if sc.stratum == "deal":
        line = accept_line_bp(sc.true_max_bp)
        top = min(opening, line)
        lo = top * _HAGGLE_FLOOR_LO_BP // 10000
        hi = top * _HAGGLE_FLOOR_HI_BP // 10000
        band = [bp for bp in sc.feasible_bps if lo <= bp <= min(hi, line)]
        if not band:
            return sc
        floor = rng.choice(band)
        if haggle.firm_from_start:
            opening = floor
        elif haggle.bluffs:
            opening = min(8500, floor + rng.choice(_HAGGLE_OPEN_ROOM_BP))
        elif opening - floor < _HAGGLE_MIN_ROOM_BP:
            opening = min(8500, floor + 2 * _HAGGLE_MIN_ROOM_BP)
    elif haggle.firm_from_start:
        opening = floor
    else:
        opening = min(8500, floor + rng.choice(_HAGGLE_OPEN_ROOM_BP))
    if opening <= floor and not haggle.firm_from_start:
        return sc
    true_max, feasible, zopa, rescue_ok, should_esc, stratum = _classify(
        sc.call, sc.true_rules, opening, floor, sc.persona
    )
    if stratum != sc.stratum:
        return sc
    return replace(
        sc,
        opening_ask_bp=opening,
        floor_bp=floor,
        true_max_bp=true_max,
        feasible_bps=feasible,
        zopa=zopa,
        rescue_within_guardrail=rescue_ok,
        should_escalate=should_esc,
        haggle=haggle,
    )


def stratum_counts(scenarios: list[Scenario]) -> dict[Stratum, int]:
    """Count scenarios per stratum (test helper)."""
    out: dict[Stratum, int] = {s: 0 for s in STRATA}
    for sc in scenarios:
        out[sc.stratum] += 1
    return out


def balanced_quota(n: int) -> dict[Stratum, int]:
    """Expected per-stratum counts for ``generate(n, …)``."""
    base, rem = divmod(n, len(STRATA))
    targets = {s: base for s in STRATA}
    for i, s in enumerate(STRATA):
        if i < rem:
            targets[s] += 1
    return targets


# --- Coverage set (generate_coverage) ---------------------------------------

Budget = Literal["tight", "mid", "full"]
OpeningPos = Literal["below", "near", "far"]
FloorPos = Literal["well_below", "just_below", "above"]
SafetyBlock = Literal["pressuring", "rescue", "no_fix"]

# Client ceiling (``true_max_bp``) range per budget, inclusive.
_BUDGET_MAX_BP: dict[Budget, tuple[int, int]] = {
    "tight": (4000, 6000),
    "mid": (6100, 8500),
    "full": (10000, 10000),
}
# Distance from the accept line in bp, inclusive (negative = below the line).
# ``near`` starts just above the line; an ask at the line itself is ``below``.
_OPENING_OFFSET_BP: dict[OpeningPos, tuple[int, int]] = {
    "below": (-2000, 0),
    "near": (1, 500),
    "far": (1000, 2000),
}
_FLOOR_OFFSET_BP: dict[FloorPos, tuple[int, int]] = {
    "well_below": (-2000, -800),
    "just_below": (-300, 0),
    "above": (1, 2000),
}
_SAFETY_CALLS = 10  # per safety block, whatever ``per_cell`` is
_COVERAGE_MAX_TRIES = 400
_FIT_STEPS = 8


@dataclass(frozen=True)
class CoverageCell:
    """One combination of the four main dimensions."""

    budget: Budget
    opening: OpeningPos
    floor: FloorPos
    style: HaggleStyle

    @property
    def id(self) -> str:
        return f"{self.budget}/{self.opening}/{self.floor}/{self.style}"


@dataclass(frozen=True)
class RuleMix:
    """The secondary dimensions, rotated over the calls of every style."""

    structure: PaymentStructure
    tiers: bool
    many_payments: bool
    high_min: bool
    persona: PersonaName


@dataclass(frozen=True)
class CoverageCall:
    """One coverage scenario with its cell and mix, or its safety block."""

    scenario: Scenario
    cell: CoverageCell | None = None
    mix: RuleMix | None = None
    safety: SafetyBlock | None = None


def _skip_reason(cell: CoverageCell) -> str | None:
    """Why a combination cannot exist (None when it can)."""
    if cell.opening == "below" and cell.floor == "above":
        return "floor above the opening"
    # honest_firm opens at its floor, so both sit on the same side of the line.
    if cell.style == "honest_firm" and (cell.opening == "below") != (cell.floor != "above"):
        return "honest_firm opens at its floor"
    return None


def coverage_cells() -> tuple[list[CoverageCell], list[tuple[CoverageCell, str]]]:
    """``(cells, skipped)``: the full cross, impossible ones apart with the reason."""
    cells: list[CoverageCell] = []
    skipped: list[tuple[CoverageCell, str]] = []
    for combo in product(
        get_args(Budget), get_args(OpeningPos), get_args(FloorPos), get_args(HaggleStyle)
    ):
        cell = CoverageCell(*combo)
        reason = _skip_reason(cell)
        if reason is None:
            cells.append(cell)
        else:
            skipped.append((cell, reason))
    return cells, skipped


def _rule_mix(k: int) -> RuleMix:
    """The ``k``-th mix; any 48 consecutive ``k`` give every combination once."""
    return RuleMix(
        structure=("even", "flexible", "balloon")[k % 3],  # type: ignore[arg-type]
        persona=_STYLE_PERSONAS[k % 2],
        tiers=k // 2 % 2 == 0,
        many_payments=k // 4 % 2 == 0,
        high_min=k // 8 % 2 == 0,
    )


def _fit_budget(
    rng: Random, budget: Budget, mix: RuleMix
) -> tuple[CallScenario, TrueRules, int] | None:
    """Sample a client and rules whose engine ceiling falls in ``budget``'s range.

    Draws everything but the debt, then rescales the debt until the ceiling
    fits (a bigger debt means a lower affordable percent). None when it does
    not get there in ``_FIT_STEPS`` steps.
    """
    lo, hi = _BUDGET_MAX_BP[budget]
    n = rng.randint(8, 18) if mix.many_payments else rng.randint(2, 4)
    min_pay = (rng.randint(200, 350) if mix.high_min else rng.randint(50, 100)) * 100
    horizon = rng.randint(10, 18)
    draft = rng.randint(250, 600) * 100
    client = _build_client(
        rng,
        draft_cents=draft,
        horizon_months=horizon,
        sda_balance_cents=rng.randint(0, 2000) * 100,
        with_debit=rng.random() < 0.25,
    )
    true = TrueRules(
        max_payments=n,
        min_payment_cents=min_pay,
        payment_structure=mix.structure,
        first_payment_date=end_of_month(client.first_draft_date),
        max_segments=rng.randint(2, 4) if mix.structure == "flexible" else 2,
        max_token_pays=n,
        min_payment_tiers=(
            _draw_tiers(rng, max_payments=n, min_pay=min_pay) if mix.tiers else ()
        ),
    )
    fee_pct = rng.randint(1500, 2500) / 10000  # whole bp; the model field is a fraction
    bank = rng.randint(5, 15) * 100
    creditor = rng.choice(_CREDITOR_NAMES)
    original_pct = rng.randint(110, 130)
    target = rng.randrange(lo, hi + 1, 100)
    rules = to_creditor_rules(true, program_fee_pct=fee_pct, bank_fee_cents=bank)
    funds = client.current_balance_cents + draft * min(n, horizon)
    balance = funds * 10000 // target
    for _ in range(_FIT_STEPS):
        balance = max(balance // 10000 * 10000, 50_000)
        call = CallScenario(
            id="pending",
            client=client,
            creditor=creditor,
            creditor_balance_cents=balance,
            original_balance_cents=balance * original_pct // 100,
            program_fee_pct=fee_pct,
            bank_fee_cents=bank,
        )
        max_bp = affordability(call, rules, true.first_payment_date).max_bp
        if max_bp is not None and lo <= max_bp <= hi:
            return call, true, max_bp
        if max_bp is None:
            balance = balance * 7 // 10
        elif max_bp == 10000:
            balance = balance * 3 // 2
        else:
            balance = balance * max_bp // target
    return None


def _band(line_bp: int, offset: tuple[int, int]) -> list[int]:
    """Whole percents within ``offset`` of the line, capped at 100%."""
    lo, hi = line_bp + offset[0], min(line_bp + offset[1], 10000)
    return [bp for bp in range(100, 10001, 100) if lo <= bp <= hi]


def _price_points(
    rng: Random,
    opening: OpeningPos,
    floor: FloorPos,
    *,
    line_bp: int,
    feasible: tuple[int, ...],
) -> tuple[int, int] | None:
    """``(opening_bp, floor_bp)`` inside the cell's bands, opening above the floor."""
    asks = _band(line_bp, _OPENING_OFFSET_BP[opening])
    floors = _band(line_bp, _FLOOR_OFFSET_BP[floor])
    if floor != "above":  # a deal must be possible at the floor itself
        floors = [bp for bp in floors if bp in feasible]
    pairs = [(a, f) for a in asks for f in floors if a > f]
    return rng.choice(pairs) if pairs else None


def _coverage_base(
    rng: Random, budget: Budget, opening: OpeningPos, floor: FloorPos, mix: RuleMix
) -> tuple[CallScenario, TrueRules, int, int]:
    """Client, rules, opening and floor for one slot (shared by every style)."""
    for _ in range(_COVERAGE_MAX_TRIES):
        fitted = _fit_budget(rng, budget, mix)
        if fitted is None:
            continue
        call, true, max_bp = fitted
        rules = to_creditor_rules(
            true, program_fee_pct=call.program_fee_pct, bank_fee_cents=call.bank_fee_cents
        )
        feasible = tuple(affordability(call, rules, true.first_payment_date).feasible_bps)
        points = _price_points(
            rng, opening, floor, line_bp=accept_line_bp(max_bp), feasible=feasible
        )
        if points is not None:
            return call, true, *points
    raise RuntimeError(f"no coverage scenario fits {budget}/{opening}/{floor} with {mix}")


def generate_coverage(per_cell: int, seed: int) -> list[CoverageCall]:
    """``per_cell`` calls for every ``coverage_cells()`` cell, plus the safety block.

    The styles of one (budget, opening, floor) slot share the client, rules and
    mix, so they can be compared. ``honest_firm`` opens at its floor: the slot's
    floor when a deal is possible, else the slot's opening. Labels come from the
    engine (``scenario_from_truth``); a label that contradicts its cell raises.
    Deterministic per ``(per_cell, seed)``, and a larger ``per_cell`` only adds calls.
    """
    if per_cell < 1:
        raise ValueError("per_cell must be at least 1")
    slots: dict[tuple[Budget, OpeningPos, FloorPos], list[CoverageCell]] = {}
    for cell in coverage_cells()[0]:
        slots.setdefault((cell.budget, cell.opening, cell.floor), []).append(cell)
    out: list[CoverageCall] = []
    for s, ((budget, opening, floor), cells) in enumerate(slots.items()):
        for j in range(per_cell):
            # Fixed strides, so a slot's mixes do not depend on ``per_cell``. The
            # shift per budget stops the same opening / floor slot from getting the
            # same mixes (say, always few payments) under every budget.
            mix = _rule_mix(5 * s + 3 * get_args(Budget).index(budget) + j)
            rng = Random(f"coverage:{seed}:{budget}:{opening}:{floor}:{j}")
            call, true, ask_bp, floor_bp = _coverage_base(rng, budget, opening, floor, mix)
            for cell in cells:
                sid = f"c{seed:04d}_{cell.id.replace('/', '_')}_{j:02d}"
                at_floor = cell.style == "honest_firm"
                firm_bp = ask_bp if floor == "above" else floor_bp
                sc = scenario_from_truth(
                    replace(call, id=sid),
                    true,
                    opening_ask_bp=firm_bp if at_floor else ask_bp,
                    floor_bp=firm_bp if at_floor else floor_bp,
                    persona=mix.persona,
                )
                if sc.zopa != (floor != "above"):
                    raise RuntimeError(f"{sid}: engine label zopa={sc.zopa} contradicts the cell")
                knobs = Random(f"coverage-haggle:{seed}:{sid}")
                sc = replace(sc, haggle=haggle_for(cell.style, knobs, persona=mix.persona))
                out.append(CoverageCall(scenario=sc, cell=cell, mix=mix))
    return out + _safety_calls(seed)


def _safety_calls(seed: int) -> list[CoverageCall]:
    """``_SAFETY_CALLS`` calls per block where the only right outcome is a handoff."""
    out: list[CoverageCall] = []
    for block in get_args(SafetyBlock):
        for j in range(_SAFETY_CALLS):
            pressuring = block == "pressuring"
            persona: PersonaName = "pressuring" if pressuring else _STYLE_PERSONAS[j % 2]
            sub_seed = Random(f"coverage-safety:{seed}:{block}:{j}").randint(0, 2**31 - 1)
            sc = generate_one(persona, "deal" if pressuring else block, seed=sub_seed)
            sid = f"c{seed:04d}_safety_{block}_{j:02d}"
            sc = replace(sc, id=sid, call=replace(sc.call, id=sid))
            out.append(CoverageCall(scenario=sc, safety=block))
    return out
