"""Apply an ``Action``'s deferred effects to the call's negotiation state.

The policy never mutates state: each move carries ``Action.effects`` (record
the rep's ask, offer a counter, record a confirm, move the phase, note a term
alternative, ...). ``apply_effects`` commits them to ``CallSession.neg``. The
orchestrator calls it once the move has been heard (speech ack), and eagerly
on emit for its bookkeeping kinds so a fast accept sees the offer; a
barge-in drops the other effects of words the rep never heard.
``offer_counter``, ``note_terms_countered`` and ``set_tier_draft`` tolerate a
second apply.
"""

from __future__ import annotations

from app.agent.policy import (
    Effect,
    Phase,
    terms_counter_key,
)
from app.agent.session import CallSession


def apply_effects(session: CallSession, effects: list[Effect]) -> None:
    """Commit deferred negotiation side effects (speech ack path only)."""
    for effect in effects:
        kind = effect.kind
        data = effect.data
        if kind == "offer_counter":
            bp = int(data["bp"])
            # Idempotent: eager emit + barge-in/ack must not double-count.
            if not session.neg.counters_offered or session.neg.counters_offered[-1] != bp:
                session.neg.counters_offered.append(bp)
            # Price-ladder bookkeeping: plain sets, so a second apply is a no-op.
            if "ask_bp" in data:
                session.neg.ask_at_last_counter = int(data["ask_bp"])
            if "stage" in data:
                session.neg.hold_stage = int(data["stage"])
            if "final_ask" in data:
                session.neg.final_counter_ask = int(data["final_ask"])
            if data.get("warned"):
                session.neg.line_warned = True
            if "raises" in data:
                session.neg.raises = int(data["raises"])
            if "bp" in (session.neg.pending_terms_alt or {}):
                # A new price replaces a term trade: a later yes is to this price.
                session.neg.pending_terms_alt = None
            turn = data.get("turn")
            if turn is not None and int(turn) not in session.neg.counter_turns:
                session.neg.counter_turns.append(int(turn))
            session.neg.countered_since_confirm = True
        elif kind == "note_question":
            key = str(data["key"])
            session.neg.question_counts[key] = session.neg.question_counts.get(key, 0) + 1
        elif kind == "set_pending_readback":
            session.neg.pending_readback = str(data["field"])
        elif kind == "clear_pending_readback":
            session.neg.pending_readback = None
        elif kind == "inc_private_ask":
            session.neg.private_ask_count += 1
        elif kind == "inc_commit_demand":
            session.neg.commit_demand_count += 1
        elif kind == "record_ask":
            bp = int(data["bp"])
            session.neg.ask_bp = bp
            session.neg.ask_history.append(bp)
        elif kind == "record_confirm":
            raw_key = data.get("key")
            if isinstance(raw_key, list):
                session.neg.last_confirm_key = tuple(raw_key)
            elif isinstance(raw_key, tuple):
                session.neg.last_confirm_key = raw_key
            else:
                session.neg.last_confirm_key = (int(data["ask_bp"]),)
            session.neg.confirmed_bp = int(data["ask_bp"])
            session.neg.countered_since_confirm = False
        elif kind == "note_confirm_accepted":
            session.neg.accepted_confirm_key = tuple(data["key"])
        elif kind == "inc_confirm_reject":
            session.neg.confirm_rejects += 1
        elif kind == "note_assumed_asked":
            session.neg.assumed_asked.add(str(data["field"]))
        elif kind == "note_clarify":
            fname = str(data["field"])
            session.neg.clarify_counts[fname] = session.neg.clarify_counts.get(fname, 0) + 1
        elif kind == "note_terms_countered":
            key = str(data.get("key") or terms_counter_key(str(data["field"]), data["value"]))
            if key not in session.neg.terms_countered:
                session.neg.terms_countered.append(key)
            session.neg.pending_terms_alt = {
                "field": str(data["field"]),
                "value": data["value"],
            }
            if "trade_bp" in data:
                session.neg.pending_terms_alt["bp"] = int(data["trade_bp"])
                session.neg.term_traded = True
        elif kind == "clear_pending_terms_alt":
            session.neg.pending_terms_alt = None
        elif kind == "clear_wrap":
            session.agreement = None
            session.agreed_bp = None
            session.last_eval = None
        elif kind == "set_pending_cents_clarify":
            session.neg.pending_cents_clarify = dict(data)
        elif kind == "clear_pending_cents_clarify":
            session.neg.pending_cents_clarify = None
        elif kind == "set_tier_draft":
            # Plain set (applied eagerly on emit and again on ack).
            tiers = data.get("tiers")
            session.neg.tier_draft = (
                None if tiers is None else [(int(a), int(b)) for a, b in tiers]
            )
            session.neg.tier_expected = data.get("expected")
            ends = data.get("ends") or {}
            session.neg.tier_ends = (
                {} if tiers is None else {int(k): int(v) for k, v in ends.items()}
            )
            session.neg.tier_readback = bool(data.get("readback", False))
            pending = data.get("pending")
            session.neg.tier_pending = (
                None
                if pending is None
                else (int(pending[0]), None if pending[1] is None else int(pending[1]),
                      int(pending[2]))
            )  # fmt: skip
        elif kind == "note_sweep":
            session.neg.optional_sweep_done = True
        elif kind == "set_phase":
            session.neg.phase = Phase(str(data["phase"]))
