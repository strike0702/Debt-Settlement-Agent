"""Plain-English explanations of policy reason codes, for the decision trace UI.

``decide()`` (and a few orchestrator-built moves) set ``Action.reason`` to a
machine code: a literal (``"max_counters"``), a field name (``ASK`` /
``READ_BACK`` / ``CLARIFY``), ``"bp=4900"`` (COUNTER / CONFIRM), or ``None``.
``reason_key`` folds those into the keys of ``REASON_TEXT``; ``reason_text``
fills the sentence's ``{placeholders}`` from the action's PUBLIC facts only.
``REASON_SHORT`` / ``reason_short`` give the same reason in a few words with no
numbers, for the trace's collapsed rows (added at emit time by ``app.voice.ws``).

This is display text for the operator and rep panels, not speech: it never
goes through NLG and never changes a decision. The private ceiling
(``max_bp``) and client financials are never placeholders, so the same text is
safe on the rep stream. Called by ``orchestrator`` when it builds the trace.
"""

from __future__ import annotations

import string
from datetime import date

from app.domain.actions import Action, Intent
from app.domain.fields import FIELDS_BY_NAME

# Every placeholder a REASON_TEXT sentence may use. All are values the agent
# speaks (PUBLIC facts) or field labels; tests assert nothing else appears.
PUBLIC_PLACEHOLDERS: frozenset[str] = frozenset(
    {
        "counter_pct",
        "settlement_pct",
        "offer_total",
        "num_payments",
        "first_payment_date",
        "alt_first_payment_date",
        "alt_min_payment_cents",
        "alt_max_payments",
        "field_label",
    }
)

# One full sentence per reason, written for a newcomer reading the trace ("we"
# is the agent). Every no-deal ending is a handoff, so the no-deal codes read
# as reasons to hand off. ``step`` / ``rep_held`` describe the two equal steps
# of the price ladder (``app.agent.policy.ladder`` module docstring).
REASON_TEXT: dict[str, str] = {
    # Opening and discovery
    "opening": (
        "We open by saying who we are and that this is an automated call, as required, "
        "then ask what payment terms the creditor can accept."
    ),
    "ask_field": (
        "We ask for the {field_label}, because we cannot check whether any payment plan "
        "works for the client without it."
    ),
    "ask_settlement": (
        "We now know all the payment rules, so the next step is to ask what percentage "
        "of the balance they would settle for."
    ),
    "read_back": (
        "We repeat the {field_label} back to the rep to confirm it, because they sounded "
        "unsure or their words did not clearly match what we heard."
    ),
    "clarify_field": (
        "The rep has given two different values for the {field_label}, so we ask which one "
        "is right."
    ),
    "tiers_ambiguous": (
        "We ask the rep to restate their minimum payments, because their wording does not "
        "say which payment each minimum starts from."
    ),
    "unaccounted_number": (
        "The rep said they were firm on a number we could not read, so we ask for it "
        "instead of reusing their earlier ask."
    ),
    "unclear": "We could not tell what the rep meant, so we ask them to say it another way.",
    "repeat_request": (
        "The rep asked us to say that again, so we repeat our last line. Nothing in the "
        "negotiation changes."
    ),
    "repeat_request_short": (
        "The rep asked again, so we give only the key point of our last line. Nothing in "
        "the negotiation changes."
    ),
    "act_unusable": (
        "The rep's reply did not fit what we had asked (for example \"that's all\" with no "
        "list open), so we ask what they meant instead of ignoring it."
    ),
    "tiers_gap": (
        "The new payment tier leaves a gap or overlaps a tier the rep gave earlier, so we "
        "ask where each minimum starts."
    ),
    "tiers_inconsistent": (
        "One of the payment tiers the rep gave does not fit the maximum payments or the "
        "minimum payment they gave earlier, so we ask which is right."
    ),
    "optional_sweep": (
        "The schedule is flexible, so before talking price we ask once whether there are "
        "tiered minimums or a limit on payment levels."
    ),
    "cents_ambiguity": (
        "The rep said a bare number, so we ask whether it means dollars or cents before "
        "using it."
    ),
    "amount_meaning": (
        "The rep named a dollar amount that could be the total settlement or the minimum "
        "for each payment, so we ask which one before using it."
    ),
    # Price moves
    "counter": (
        "We offer {counter_pct} ({offer_total}). We start well below their ask and, when "
        "they come down, we move up by half as much, never past our limit for this client."
    ),
    # Display variant (not a reason code): the engine returned no offer total.
    "counter_no_total": (
        "We offer {counter_pct}. We start well below their ask and, when they come down, "
        "we move up by half as much, never past our limit for this client."
    ),
    "hold": (
        "We repeat our offer of {counter_pct} and ask the rep to come down, because they "
        "did not move since our last offer."
    ),
    "step": (
        "We move up to {counter_pct}, because the rep is holding their number. We close the "
        "gap in two equal steps: first halfway to their number or our limit, whichever is "
        "lower, then all the way to it."
    ),
    "final_counter": (
        "The rep says they cannot go lower, so we make one last offer of {counter_pct}, "
        "halfway to their number. If they repeat their number, we take it."
    ),
    "above_line_warning": (
        "The rep says they cannot go below a number above our limit, so we say once that it "
        "is too high and repeat our offer of {counter_pct}. If they insist, we hand off."
    ),
    "above_line_warning_raise": (
        "The rep says they cannot go below a number above our limit, so we say once that it "
        "is too high and move up a little, to {counter_pct}. If they insist, we hand off."
    ),
    "shrinking_step": (
        "We move up to {counter_pct}. Each raise covers a smaller part of the gap to their "
        "number or our limit, whichever is lower, so the rep can hear that we are running out."
    ),
    "confirm": (
        "We agree to {settlement_pct} because the client can afford a payment plan at that "
        "level, and we repeat the terms so the rep can say yes."
    ),
    "ask_within_offer": (
        "We agree to {settlement_pct} because the rep is now asking for no more than we "
        "already offered."
    ),
    "rep_firm": (
        "We agree to {settlement_pct}: the rep repeated their number after our last offer, "
        "and it is within our limit for this client."
    ),
    "rep_held": (
        "We agree to {settlement_pct}: the rep held their number through our pause and both "
        "steps, and it is within our limit for this client."
    ),
    "counters_exhausted": (
        "We agree to {settlement_pct} because we have made every counteroffer we are "
        "allowed, and their ask is within our limit for this client."
    ),
    "no_lower_counter": (
        "We agree to {settlement_pct} without countering, because no lower percentage "
        "could be scheduled for the client."
    ),
    "terms_revised": (
        "We confirm {settlement_pct} again because the payment rules changed after we "
        "last confirmed it."
    ),
    # Non-price alternatives
    "alt_first_payment_date": (
        "We suggest a first payment on {alt_first_payment_date}, because with the start "
        "date they asked for, no payment plan fits the client's savings."
    ),
    # Display variant (not a reason code): the rep never gave a start date, so the
    # date that did not fit was our assumed default, not theirs.
    "alt_first_payment_date_assumed": (
        "We ask whether payment could start on {alt_first_payment_date}, because the rep "
        "has not given a start date and that one lets a payment plan fit the client's "
        "savings."
    ),
    # Worded for both cases: the rep may have stated the term or we assumed it
    # (``policy._counter_terms_action(rep_stated=...)``), so neither blames the rep.
    "alt_min_payment_cents": (
        "We ask whether the minimum payment could be {alt_min_payment_cents}, because at "
        "the current minimum no payment plan fits the client's savings."
    ),
    "alt_max_payments": (
        "We ask whether up to {alt_max_payments} payments would be possible, because with "
        "more payments a payment plan fits the client's savings."
    ),
    # Wrap
    "confirmed": "The rep agreed to the payment plan, so we send it to the client to approve.",
    "thanks_accept": (
        "The rep has agreed and the proposal is going to the client, so we thank them and "
        "close the call."
    ),
    "post_wrap": "The proposal has already gone to the client, so we close the call politely.",
    "already_ended": "The call has already ended, so we close politely.",
    "schedule_detail": "The rep asked for the details, so we read out the payment schedule.",
    "schedule_detail_post_wrap": (
        "The rep asked to hear the payment schedule after the proposal was sent, so we "
        "read it out."
    ),
    "changed_after_proposal": (
        "The rep changed the terms after we sent the proposal to the client, so a "
        "specialist reviews it instead of reopening the deal on this call."
    ),
    "rep_ended": (
        "The rep ended the conversation without a deal, so we say a specialist will "
        "follow up, and the call is handed off."
    ),
    "rep_ended_after_wrap": (
        "The rep ended the conversation after the proposal was sent, so we close the call."
    ),
    # Guardrails
    "private_info": (
        "We decline, because the rep asked about the client's private finances, which we "
        "never share."
    ),
    "sensitive_request": (
        "We hand the call to a person, because the rep asked again for the client's private "
        "information after we said no."
    ),
    "commitment": "We do not commit on the call, because only the client can approve a settlement.",
    "commitment_demand": (
        "We hand the call to a person, because the rep keeps insisting on a binding promise "
        "during the call."
    ),
    "hostile": "We hand the call to a person, because the conversation became too hostile.",
    "contradiction_unresolved": (
        "We hand the call to a person, because asking twice did not clear up the "
        "conflicting terms."
    ),
    "tiers_unresolved": (
        "We hand the call to a person, because the minimum payment rules were still unclear "
        "after we asked twice."
    ),
    "amount_meaning_unresolved": (
        "We hand the call to a person, because after we asked twice it was still unclear "
        "whether the rep's dollar amount was the total settlement or the minimum per payment."
    ),
    "already_escalated": (
        "We wait for a person to take over, "
        "because a specialist still needs to join the call."
    ),
    "out_of_guardrail": (
        "We hand the call to a person, because no payment plan fits these rules unless the "
        "client adds money, and only the client can agree to that."
    ),
    # Handoffs (a call ends only as a deal or a handoff)
    "infeasible": (
        "We hand the call to a person, because no payment plan fits the client's savings "
        "under these rules, and changing a term would not help."
    ),
    "no_legal_counter": (
        "We hand the call to a person, because there is no percentage below their ask "
        "that we can offer for this client."
    ),
    "max_counters": (
        "We hand the call to a person, because we have made every counteroffer we are "
        "allowed and their ask is still above our limit for this client."
    ),
    "above_accept_line": (
        "We hand the call to a person, because the rep's number is above the most we may "
        "accept for this client and they will not come down."
    ),
    "confirm_unacked": (
        "We hand the call to a person, "
        "because the rep never agreed to the proposed schedule."
    ),
    "confirm_rejected": (
        "We hand the call to a person, because the rep rejected the schedule and we had "
        "already checked every term we had assumed."
    ),
    "max_turns": (
        "We hand the call to a person, because it went on too long without an agreement."
    ),
    "repeated_question": (
        "We hand the call to a person instead of asking the same question a third time."
    ),
    "no_progress": (
        "We hand the call to a person, because the rep's last few replies added nothing new."
    ),
    "wants_to_end": (
        "The rep wants to stop without a deal, so we say a specialist will follow up, and "
        "the call is handed off."
    ),
}

# The same reasons in a few words, with no numbers (the turn's title carries
# the number), for the collapsed rows of the trace list. Same keys as REASON_TEXT.
REASON_SHORT: dict[str, str] = {
    "opening": "Required introduction, then ask for their terms.",
    "ask_field": "We need this term before we can check any plan.",
    "ask_settlement": "All the payment rules are known, so price comes next.",
    "read_back": "Making sure we heard an unclear term right.",
    "clarify_field": "The rep gave two different values.",
    "tiers_ambiguous": "Their minimum payment rules were unclear.",
    "tiers_inconsistent": "A tier does not fit their other rules.",
    "unaccounted_number": "Their new number was unclear, so we ask for it.",
    "unclear": "We did not understand, so we ask again.",
    "repeat_request": "They asked us to repeat our last line.",
    "repeat_request_short": "They asked again, so we say the key point.",
    "act_unusable": "Their reply did not fit our question, so we ask.",
    "tiers_gap": "A new tier does not join up with the earlier ones.",
    "optional_sweep": "Flexible schedule, so we ask about tiers and level limits.",
    "cents_ambiguity": "Dollars or cents? We ask before using it.",
    "amount_meaning": "Total or per payment? We ask before using it.",
    "counter": "A step toward their ask, within our limit.",
    "counter_no_total": "A step toward their ask, within our limit.",
    "hold": "They did not move, so we hold our offer.",
    "step": "They are holding: halfway, then the rest, in equal steps.",
    "final_counter": "They will not go lower; one last offer halfway.",
    "above_line_warning": "Too high for us; one warning before we hand off.",
    "above_line_warning_raise": "Too high for us; one warning with a small raise.",
    "shrinking_step": "A raise, smaller than the one before.",
    "confirm": "The client can afford it, so we ask for a yes.",
    "ask_within_offer": "Their ask is no more than our own offer.",
    "rep_firm": "They repeated their number, and it is within our limit.",
    "rep_held": "They held through both steps, within our limit.",
    "counters_exhausted": "No counteroffers left, and their ask is within our limit.",
    "no_lower_counter": "No lower offer could be scheduled.",
    "terms_revised": "The rules changed since we last confirmed.",
    # Neutral on purpose: ``app.voice.ws`` keys the short form by reason code only,
    # and each code covers a term the rep gave and one we assumed.
    "alt_first_payment_date": "Asked for a start date that fits the client's plan.",
    "alt_first_payment_date_assumed": "Asked for a start date that fits the client's plan.",
    "alt_min_payment_cents": "Asked for a minimum payment that fits the client's plan.",
    "alt_max_payments": "Asked for more payments, so a plan fits the client.",
    "confirmed": "The rep agreed; the client approves next.",
    "thanks_accept": "Deal agreed, so we thank them and close.",
    "post_wrap": "The proposal is already with the client.",
    "already_ended": "The call has already ended.",
    "schedule_detail": "The rep asked for the details.",
    "schedule_detail_post_wrap": "The rep asked to hear the schedule.",
    "changed_after_proposal": "Terms changed after the proposal; a specialist reviews.",
    "rep_ended": "The rep ended the call; a specialist follows up.",
    "rep_ended_after_wrap": "The rep ended the call after the proposal.",
    "private_info": "They asked about the client's private finances.",
    "sensitive_request": "They kept asking for private information.",
    "commitment": "Only the client can approve a settlement.",
    "commitment_demand": "They kept demanding a binding promise.",
    "hostile": "The conversation became too hostile.",
    "contradiction_unresolved": "Conflicting terms stayed unresolved.",
    "tiers_unresolved": "The minimum payment rules stayed unclear.",
    "amount_meaning_unresolved": "What their dollar amount covers stayed unclear.",
    "already_escalated": "Waiting for a specialist to join.",
    "out_of_guardrail": "Only extra money from the client would make a plan work.",
    "infeasible": "No affordable plan fits their rules.",
    "no_legal_counter": "Nothing below their ask is within our limit.",
    "max_counters": "Out of counteroffers, and their ask is above our limit.",
    "above_accept_line": "Their number is above our limit.",
    "confirm_unacked": "The rep never agreed to the schedule.",
    "confirm_rejected": "The rep rejected the schedule.",
    "max_turns": "The call ran too long without a deal.",
    "repeated_question": "Same question a third time; a person takes over.",
    "no_progress": "Several replies with nothing new.",
    "wants_to_end": "The rep wants to stop; a specialist follows up.",
}

# Codes that only a default-off setting can emit (Phase 80, DECISIONS D32). Kept out of
# REASON_TEXT, whose keys a test pins; move them there when a setting is adopted.
_OPTIONAL_REASONS: dict[str, tuple[str, str]] = {
    "term_trade": (
        "The rep insists on a number above our limit, so before handing off we offer better "
        "payment terms once, in return for {counter_pct}.",
        "Better terms for a lower price, before we hand off.",
    ),
}

# Intent-level fallback when a code is unknown (new code without an entry).
_GENERIC = "Our code chose this move ({intent})."
_MISSING_VALUE = "that value"

# ``reason=None`` → key by intent; any other intent falls through to the generic line.
_NONE_REASON_KEY: dict[Intent, str] = {
    Intent.OPENING: "opening",
    Intent.ASK_SETTLEMENT: "ask_settlement",
    Intent.CONFIRM_SCHEDULE: "confirm",
    Intent.COUNTER: "counter",
}
_FIELD_REASON_KEY: dict[Intent, str] = {
    Intent.ASK: "ask_field",
    Intent.READ_BACK: "read_back",
    Intent.CLARIFY: "clarify_field",
}


def reason_key(intent: Intent | str, reason: str | None) -> str:
    """Fold a raw reason code into a ``REASON_TEXT`` key (may be absent for new codes)."""
    intent = Intent(intent)
    if reason is None:
        return _NONE_REASON_KEY.get(intent, intent.value.lower())
    if reason.startswith("bp="):
        return "counter" if intent == Intent.COUNTER else "confirm"
    if reason in FIELDS_BY_NAME and intent in _FIELD_REASON_KEY:
        return _FIELD_REASON_KEY[intent]
    return reason


class _Fill(string.Formatter):
    """``str.format`` that substitutes a neutral word for a missing value."""

    def get_value(self, key: int | str, args: object, kwargs: dict[str, str]) -> str:  # type: ignore[override]
        return kwargs.get(str(key), _MISSING_VALUE)


def reason_short(intent: Intent | str, reason: str | None) -> str | None:
    """The few-word, number-free form of a reason (``None`` for an unknown code)."""
    key = reason_key(intent, reason)
    return REASON_SHORT.get(key) or _OPTIONAL_REASONS.get(key, (None, None))[1]


def _objects_to_rep_date(action: Action) -> bool:
    """Whether the start-date alt objects to a date the rep gave (vs our assumed default).

    The reason code is the same either way; ``policy._counter_terms_action`` only
    says "does not fit" when the rep stated the date, so the spoken template tells.
    """
    return "does not fit" in (action.template_override or "does not fit")


def reason_text(action: Action, ref: date) -> str:
    """One plain-English sentence for ``action.reason``, filled from PUBLIC facts only."""
    key = reason_key(action.intent, action.reason)
    if key == "counter" and "offer_total" not in action.facts:
        key = "counter_no_total"
    if key == "alt_first_payment_date" and not _objects_to_rep_date(action):
        key = "alt_first_payment_date_assumed"
    template = REASON_TEXT.get(key) or _OPTIONAL_REASONS.get(key, (None, None))[0]
    if template is None:
        return _GENERIC.format(intent=action.intent.value.replace("_", " ").lower())
    values: dict[str, str] = {
        fid: fact.render(ref)
        for fid, fact in action.facts.items()
        if fact.visibility == "PUBLIC" and fid in PUBLIC_PLACEHOLDERS
    }
    spec = FIELDS_BY_NAME.get(action.reason or "")
    label = action.text_slots.get("field_label") or (spec.label if spec else None)
    if label:
        values["field_label"] = label
    return _Fill().format(template, **values)
