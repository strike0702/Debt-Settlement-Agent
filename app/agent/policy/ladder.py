"""Price ladder (``_negotiate``): how the agent haggles over the settlement percentage.

The *accept line* is 75% of the client's ceiling (``accept_line_bp``, rounded
down); we never offer above it and accept only at or below it, and only at a
bp the engine can schedule.

- The rep's first number is never accepted: we counter at the anchor
  (``anchor_ratio`` × min(ask, line)). Only when no lower legal counter exists
  may we accept it (``no_lower_counter``).
- Rep moved down since our last counter: we concede half their move
  (``concession_factor``), and the hold / step count resets.
- Rep did not move: hold once (restate our offer), then two equal steps that
  split the gap between our held offer and min(ask, line), the second landing on
  it; then accept if their ask is at or
  below the line (``rep_held``), else hand off (``above_accept_line``).
- Rep firm: above the line → warn once, then hand off; else one final counter halfway
  between our last offer and their number, and accept when they repeat it
  (``rep_firm``).
- ``max_counters`` spoken counters (holds included) caps the ladder: accept at
  or below the line (``counters_exhausted``), else hand off (``max_counters``).

Three settings shape this (Phase 79, DECISIONS D31); the first two are on by default:
- ``warn_before_handoff``: the first firm ask above the line, opening number
  included, gets a warning plus our offer (``above_line_warning``, a hold that
  counts toward ``max_counters``); the next one hands off. Off: hand off at once.
- ``label_final_offer``: a raise to the top of our range (highest legal bp at
  or below the line) says it is the best we can do.
- ``round_counters``: ``round_bp``, a multiple of 5% just below the computed bp.

Four more are off by default (Phase 80, DECISIONS D32):
- ``shrinking_steps``: every raise is a share of the gap to min(ask, line), 1/2 then
  1/3 then 1/6 of it, so the third lands on it. It replaces both the half-move
  concession and the two equal steps. Holds: the first time the rep does not move we
  hold, once per call (a warning counts as that hold); after that every reply gets a
  raise, whether they moved or not, until no legal bp is left.
- ``adaptive_anchor``: an ask within ``NEAR_LINE_BP`` of the line is countered at the
  midpoint between ``anchor_ratio`` × min(ask, line) and min(ask, line).
- ``warn_with_raise``: the warning also raises a standing offer by a quarter of its gap
  to the line. A warning on the opening number has no offer to raise.
- ``term_trade_when_firm``: firm again after the warning gets one ``term_trade`` (found
  by ``app.agent.term_alts.find_term_trade``) before the handoff.

Called from the last step of ``cascade._decide_negotiate``; ``anchor_bp``,
``step_bp`` and ``round_bp`` are the ladder arithmetic (integer bp).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.adapter.engine_adapter import Affordability
from app.agent.policy.moves import _confirm_action, _handoff, term_trade_action
from app.agent.policy.state import SHRINK_REASON, WARN_RAISE_REASON, WARN_REASON, _Turn
from app.domain.actions import Action, Effect, Intent, Phase
from app.domain.facts import Fact
from app.domain.negotiation import accept_line_bp


def anchor_bp(*, ask_bp: int, line_bp: int, legal: list[int], anchor_ratio: float) -> int | None:
    """Opening counter: highest legal bp ≤ ``anchor_ratio`` × min(ask, line), below the ask.

    ``legal`` is the feasible grid at or below the accept line. Falls back to
    the lowest legal bp below the ask; ``None`` when nothing legal is below it.
    """
    below = [bp for bp in legal if bp < ask_bp]
    if not below:
        return None
    cap = int(Decimal(str(anchor_ratio)) * Decimal(min(ask_bp, line_bp)))
    under = [bp for bp in below if bp <= cap]
    return max(under) if under else min(below)


def step_bp(*, prev: int, raw: int, ceiling: int, legal: list[int]) -> int | None:
    """Next counter above ``prev``: highest legal bp ≤ ``raw``, else the next legal bp up.

    Never above ``ceiling`` (exclusive bound = the rep's ask, or the line + 1).
    ``None`` when no legal bp lies strictly between ``prev`` and ``ceiling``.
    """
    room = [bp for bp in legal if prev < bp < ceiling]
    if not room:
        return None
    under = [bp for bp in room if bp <= raw]
    return max(under) if under else min(room)


# ``adaptive_anchor``: how close to the line, above or below, counts as near.
NEAR_LINE_BP = 500


def adaptive_ratio(*, ask_bp: int, line_bp: int, anchor_ratio: float) -> float:
    """``anchor_ratio``, or halfway from it to 1 when the ask is near the line."""
    if abs(ask_bp - line_bp) > NEAR_LINE_BP:
        return anchor_ratio
    return float((Decimal(str(anchor_ratio)) + 1) / 2)


# ``shrinking_steps``: 1/2, 1/3 and 1/6 of the first gap, written as shares of what is
# left of it (1/2, then 2/3 of the rest, then all of it), so a moved target still works.
_SHRINK_SHARES = ((1, 2), (2, 3), (1, 1))


def shrink_bp(*, prev: int, target: int, raises: int, legal: list[int]) -> int | None:
    """The next raise after ``raises`` earlier ones; None when nothing legal is left."""
    num, den = _SHRINK_SHARES[min(raises, len(_SHRINK_SHARES) - 1)]
    raw = prev + max(0, target - prev) * num // den
    return step_bp(prev=prev, raw=raw, ceiling=target + 1, legal=legal)


_ROUND_TO_BP = 500
_ROUND_MAX_BP = 200


def round_bp(bp: int, *, prev: int, legal: list[int]) -> int:
    """A multiple of 5% instead of ``bp``: legal, above ``prev``, at most 2 points below.

    Never rounds up. The top of our range stays exact: rounding it would lose a
    rep whose floor is just under the line, and it would not be our best offer.
    """
    low = bp - bp % _ROUND_TO_BP
    if bp == legal[-1] or bp - low > _ROUND_MAX_BP or low <= prev or low not in legal:
        return bp
    return low


# COUNTER templates for the price-ladder moves; ``{offer_total}`` is required
# because ``Orchestrator._enrich_action`` makes it so for every COUNTER.
_HOLD_TEMPLATE = (
    "We are staying at {counter_pct} of the balance, which is {offer_total}. "
    "Can you come down from your number?"
)
_FINAL_COUNTER_TEMPLATE = (
    "We can meet you partway at {counter_pct} of the balance, which is "
    "{offer_total}. Would that work?"
)
_BEST_OFFER_TEMPLATE = (
    "This is the best I can do today. We can offer {counter_pct} of the balance, which is "
    "{offer_total}. Would that work?"
)
# Says nothing about where the limit is. Opening: no offer is standing yet, so no "still".
_WARN_TEMPLATE = (
    "That's well beyond what I can agree to on this call. We're still at {counter_pct} of the "
    "balance, which is {offer_total}. Is there any room to come down?"
)
_WARN_OPENING_TEMPLATE = (
    "That's well beyond what I can agree to on this call. We can offer {counter_pct} of the "
    "balance, which is {offer_total}. Is there any room to come down?"
)
_WARN_RAISE_TEMPLATE = (
    "That's well beyond what I can agree to on this call. I can move to {counter_pct} of the "
    "balance, which is {offer_total}. Is there any room to come down?"
)


def _counter_action(
    c_next: int,
    effects: list[Effect],
    *,
    counter_offer_total_cents: int | None = None,
    ask_bp: int | None = None,
    turn: int | None = None,
    stage: int = 0,
    final_ask: int | None = None,
    warned: bool = False,
    raises: int | None = None,
    reason: str | None = None,
    template: str | None = None,
) -> Action:
    """Emit COUNTER at ``c_next`` with optional spoken offer total.

    ``offer_counter`` carries the ladder bookkeeping (rep's ask now, hold / step
    stage after this move, final-counter ask, turn), applied idempotently on
    eager emit and again on speech ack.
    """
    facts: dict[str, Fact] = {
        "counter_pct": Fact(
            id="counter_pct",
            kind="pct",
            value=c_next,
            visibility="PUBLIC",
            source="engine",
        ),
    }
    if counter_offer_total_cents is not None:
        facts["offer_total"] = Fact(
            id="offer_total",
            kind="money",
            value=counter_offer_total_cents,
            visibility="PUBLIC",
            source="engine",
        )
    data: dict[str, Any] = {"bp": c_next, "stage": stage}
    if ask_bp is not None:
        data["ask_bp"] = ask_bp
    if turn is not None:
        data["turn"] = turn
    if final_ask is not None:
        data["final_ask"] = final_ask
    if warned:
        data["warned"] = True
    if raises is not None:
        data["raises"] = raises
    return Action(
        intent=Intent.COUNTER,
        facts=facts,
        required={"counter_pct"},
        effects=effects
        + [
            Effect(kind="offer_counter", data=data),
            Effect(kind="set_phase", data={"phase": Phase.NEGOTIATE.value}),
        ],
        next_phase=Phase.NEGOTIATE,
        reason=reason or f"bp={c_next}",
        template_override=template,
    )


def _confirm_required(confirm_facts: dict[str, Fact] | None) -> set[str]:
    """Schedule facts a CONFIRM must speak when the orchestrator supplied them."""
    return set(confirm_facts or {}) & {"offer_total", "num_payments", "first_payment_date"}


# Hold stages: 1 = held once, 2 and 3 = first and second equal step taken.
_LAST_HOLD_STAGE = 3


def _negotiate(t: _Turn, ask_bp: int, afford: Affordability) -> Action:
    """The price ladder (module docstring); every accept is a CONFIRM at a feasible bp.

    Order: ask within our offer → rep's first number → firm above the line
    (``firm_above_line``) → repeat after our final counter → firm →
    ``max_counters`` cap → rep moved (concede half) → hold → two equal steps to
    min(ask, line) → accept at or below the line, else hand off.
    """
    neg, cfg, a = t.neg, t.cfg, t.turn
    assert afford.max_bp is not None
    line = accept_line_bp(afford.max_bp, cfg.accept_line_pct_of_max_bp)
    legal = sorted(bp for bp in afford.feasible_bps if bp <= line)
    acceptable = ask_bp <= line and ask_bp in afford.feasible_bps

    def confirm(bp: int, reason: str) -> Action:
        return _confirm_action(
            ask_bp=bp,
            belief=t.belief,
            confirm_facts=t.confirm_facts,
            effects=t.effects,
            required=_confirm_required(t.confirm_facts),
            reason=reason,
        )

    def settle(accept_reason: str, over_line_reason: str = "above_accept_line") -> Action:
        if acceptable:
            return confirm(ask_bp, accept_reason)
        reason = over_line_reason if ask_bp > line else "no_legal_counter"
        return _handoff(t.effects, reason)

    def counter(bp: int, stage: int, **kw: Any) -> Action:
        return _counter_action(
            bp,
            t.effects,
            counter_offer_total_cents=t.counter_offer_total_cents,
            ask_bp=ask_bp,
            turn=neg.turn_idx,
            stage=stage,
            **kw,
        )

    def new_counter(bp: int, stage: int, *, prev: int = 0, **kw: Any) -> Action:
        """A counter above ``prev``, after the rounding and final-offer settings."""
        if cfg.round_counters:
            bp = round_bp(bp, prev=prev, legal=legal)
        if cfg.label_final_offer and prev and bp == legal[-1]:
            kw["template"] = _BEST_OFFER_TEMPLATE
        return counter(bp, stage, **kw)

    def anchor() -> int | None:
        ratio = cfg.anchor_ratio
        if cfg.adaptive_anchor:
            ratio = adaptive_ratio(ask_bp=ask_bp, line_bp=line, anchor_ratio=ratio)
        return anchor_bp(ask_bp=ask_bp, line_bp=line, legal=legal, anchor_ratio=ratio)

    def firm_above_line(offer: int | None) -> Action:
        """Warn once (restate or raise ``offer``), then one term trade, then hand off.

        Each of the first two only when its setting is on.
        """
        if (
            cfg.term_trade_when_firm
            and neg.line_warned
            and not neg.term_traded
            and neg.confirmed_bp is None
            and t.term_trade is not None
        ):
            field, value, bp = t.term_trade
            return term_trade_action(field=field, value=value, bp=bp, effects=t.effects)
        if (
            not cfg.warn_before_handoff
            or neg.line_warned
            or offer is None
            or len(neg.counter_turns) >= cfg.max_counters
        ):
            return _handoff(t.effects, "above_accept_line")
        opening = c_prev is None
        if cfg.warn_with_raise and not opening:
            raw = offer + (line - offer) // 4
            raised = step_bp(prev=offer, raw=raw, ceiling=line + 1, legal=legal)
            if raised is not None:
                if cfg.round_counters:
                    raised = round_bp(raised, prev=offer, legal=legal)
                return counter(
                    raised,
                    max(1, neg.hold_stage),
                    warned=True,
                    reason=WARN_RAISE_REASON,
                    template=_WARN_RAISE_TEMPLATE,
                )
        return counter(
            offer,
            # The warning is a hold: a later plain repeat goes on to the steps.
            0 if opening else max(1, neg.hold_stage),
            warned=True,
            reason=WARN_REASON,
            template=_WARN_OPENING_TEMPLATE if opening else _WARN_TEMPLATE,
        )

    prior = list(neg.counters_offered)
    if neg.confirmed_bp is not None:
        prior.append(neg.confirmed_bp)
    # Rep now asks no more than we already offered: take the lower number.
    if prior and ask_bp <= max(prior):
        if acceptable:
            return confirm(ask_bp, "ask_within_offer")
        best = max(prior)
        if best <= line and best in afford.feasible_bps:
            return confirm(best, "ask_within_offer")

    c_prev = neg.counters_offered[-1] if neg.counters_offered else None
    if c_prev is not None and c_prev > line:
        # Revised terms lowered the line under our last offer: never restate it.
        return settle("rep_held")
    if c_prev is not None and t.accepted_term_alt:
        # A yes to a term change reshaped the curve: re-anchor if that moves us up
        # (the old counter can be a token percent the new terms made obsolete).
        fresh = anchor()
        if fresh is not None and fresh > c_prev:
            # A new opening offer, so the shrinking shares start over.
            return new_counter(fresh, 0, prev=c_prev, raises=0 if cfg.shrinking_steps else None)
    if c_prev is None:
        # The rep's first number is never accepted while a lower legal counter exists.
        first = anchor()
        if a.firm and ask_bp > line:
            if first is not None and cfg.round_counters:
                first = round_bp(first, prev=0, legal=legal)
            return firm_above_line(first)
        if first is None:
            return settle("no_lower_counter", over_line_reason="no_legal_counter")
        if a.firm:
            final = step_bp(prev=first, raw=(first + ask_bp) // 2, ceiling=ask_bp, legal=legal)
            return new_counter(
                final if final is not None else first,
                0,
                final_ask=ask_bp,
                reason="final_counter",
                template=_FINAL_COUNTER_TEMPLATE,
            )
        return new_counter(first, 0)

    if a.firm and ask_bp > line:
        return firm_above_line(c_prev)
    # They repeated (or bettered) their number after our final counter: accept.
    if neg.final_counter_ask is not None and ask_bp <= neg.final_counter_ask:
        return settle("rep_firm")
    if a.firm:
        if len(neg.counter_turns) >= cfg.max_counters:
            return settle("counters_exhausted", over_line_reason="max_counters")
        final = step_bp(prev=c_prev, raw=(c_prev + ask_bp) // 2, ceiling=ask_bp, legal=legal)
        if final is None:
            return settle("rep_firm")
        return new_counter(
            final,
            0,
            prev=c_prev,
            final_ask=ask_bp,
            reason="final_counter",
            template=_FINAL_COUNTER_TEMPLATE,
        )
    if len(neg.counter_turns) >= cfg.max_counters:
        return settle("counters_exhausted", over_line_reason="max_counters")

    target = min(ask_bp, line)
    moved = neg.ask_at_last_counter is not None and ask_bp < neg.ask_at_last_counter
    if cfg.shrinking_steps:
        held = neg.hold_stage
        if not moved and held == 0:
            return counter(c_prev, 1, reason="hold", template=_HOLD_TEMPLATE)
        nxt = shrink_bp(prev=c_prev, target=target, raises=neg.raises, legal=legal)
        if nxt is not None:
            return new_counter(
                nxt, held, prev=c_prev, raises=neg.raises + 1, reason=SHRINK_REASON
            )
        if moved:
            return counter(c_prev, held, reason="hold", template=_HOLD_TEMPLATE)
        return settle("rep_held")
    if moved:
        assert neg.ask_at_last_counter is not None
        give = int(
            Decimal(str(cfg.concession_factor)) * Decimal(neg.ask_at_last_counter - ask_bp)
        )
        nxt = step_bp(prev=c_prev, raw=c_prev + give, ceiling=min(ask_bp, line + 1), legal=legal)
        if nxt is None or nxt > c_prev + give:
            # Half their move does not reach the next legal bp: restate our offer.
            return counter(c_prev, 0, reason="hold", template=_HOLD_TEMPLATE)
        return new_counter(nxt, 0, prev=c_prev)

    stage = neg.hold_stage
    if stage == 0:
        return counter(c_prev, 1, reason="hold", template=_HOLD_TEMPLATE)
    if stage < _LAST_HOLD_STAGE:
        # Two equal steps from the held offer: the first goes half the gap, the
        # second lands on the target itself (highest legal bp at or below it).
        raw = c_prev + max(0, target - c_prev) // 2 if stage == 1 else target
        nxt = step_bp(prev=c_prev, raw=raw, ceiling=target + 1, legal=legal)
        if nxt is not None:
            return new_counter(nxt, stage + 1, prev=c_prev, reason="step")
    return settle("rep_held")
