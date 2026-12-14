"""REASON_TEXT covers every reason code ``decide()`` and the orchestrator emit."""

from __future__ import annotations

import re
import string
from datetime import date
from pathlib import Path

import pytest

from app.agent.reasons import (
    PUBLIC_PLACEHOLDERS,
    REASON_SHORT,
    REASON_TEXT,
    reason_key,
    reason_short,
    reason_text,
)
from app.domain.actions import Action, Intent, Phase
from app.domain.facts import Fact
from app.domain.fields import FIELDS_BY_NAME
from app.store.audit import AuditLog
from eval.run_eval import _build_settings, run_one_scenario
from sim.scenarios import generate
from tests.engine.sharding import assert_partition, param_values, shard

_REF = date(2026, 3, 1)
_LITERAL_REASON = re.compile(r'reason="([a-z_]+)"')


_POLICY_SRC = "".join(p.read_text() for p in sorted(Path("app/agent/policy").glob("*.py")))


def _literal_codes(path: str) -> set[str]:
    return set(_LITERAL_REASON.findall(Path(path).read_text()))


def test_every_literal_reason_code_in_policy_and_orchestrator_has_text() -> None:
    codes = set(_LITERAL_REASON.findall(_POLICY_SRC)) | _literal_codes("app/agent/orchestrator.py")
    # Confirm-path reasons are passed positionally through ``confirm("...")``.
    codes |= set(re.findall(r'confirm\("([a-z_]+)"\)', _POLICY_SRC))
    assert codes, "regex found no reason codes"
    missing = sorted(c for c in codes if c not in REASON_TEXT)
    assert missing == []


def test_dynamic_reason_codes_normalize_to_keys() -> None:
    assert reason_key(Intent.COUNTER, "bp=4900") == "counter"
    assert reason_key(Intent.CONFIRM_SCHEDULE, "bp=4500") == "confirm"
    assert reason_key(Intent.CONFIRM_SCHEDULE, None) == "confirm"
    assert reason_key(Intent.ASK, "max_payments") == "ask_field"
    assert reason_key(Intent.READ_BACK, "min_payment_cents") == "read_back"
    assert reason_key(Intent.CLARIFY, "max_payments") == "clarify_field"
    assert reason_key(Intent.OPENING, None) == "opening"
    assert reason_key(Intent.ASK_SETTLEMENT, None) == "ask_settlement"
    assert reason_key(Intent.NO_DEAL_WRAP, "infeasible") == "infeasible"
    for field in FIELDS_BY_NAME:
        assert reason_key(Intent.ASK, field) in REASON_TEXT


def test_placeholders_are_public_only() -> None:
    fmt = string.Formatter()
    for key, text in REASON_TEXT.items():
        names = {n for _, n, _, _ in fmt.parse(text) if n}
        assert names <= PUBLIC_PLACEHOLDERS, (key, names - PUBLIC_PLACEHOLDERS)
    # The PRIVATE ceiling and client financials are never placeholders.
    assert not {"max_bp", "draft_amount", "balance", "program_fee"} & PUBLIC_PLACEHOLDERS


def test_reason_text_fills_public_facts_and_never_digits_from_private() -> None:
    action = Action(
        intent=Intent.COUNTER,
        facts={
            "counter_pct": Fact(
                id="counter_pct", kind="pct", value=4900, visibility="PUBLIC", source="engine"
            ),
            "secret": Fact(
                id="secret", kind="money", value=123456, visibility="PRIVATE", source="engine"
            ),
        },
        next_phase=Phase.NEGOTIATE,
        reason="bp=4900",
    )
    text = reason_text(action, _REF)
    assert "49%" in text
    assert "1,234" not in text and "{" not in text


def test_reason_text_unknown_code_is_generic_not_error() -> None:
    action = Action(intent=Intent.CLOSE, next_phase=Phase.END, reason="brand_new_code")
    assert reason_text(action, _REF)


def test_reason_text_missing_placeholder_falls_back_to_plain_sentence() -> None:
    # COUNTER without its fact (should not happen) still yields a sentence, no braces.
    action = Action(intent=Intent.COUNTER, next_phase=Phase.NEGOTIATE, reason="bp=4900")
    text = reason_text(action, _REF)
    assert text and "{" not in text


EVAL_SHARDS = 4


@pytest.mark.slow
@pytest.mark.parametrize("k", range(EVAL_SHARDS))
async def test_every_reason_code_in_100_seed_oracle_eval_has_text(tmp_path: Path, k: int) -> None:
    """Same run as the CI eval (``--nlu oracle --scenarios 100 --seed 7``), in shards."""
    settings = _build_settings(profile="offline", nlg="template", nlu="oracle")
    seen: set[tuple[str, str | None]] = set()
    for sc in shard(generate(100, 7), k, EVAL_SHARDS):
        r = await run_one_scenario(
            sc, settings=settings, llm=None, sim_phrasing="template", audit_dir=tmp_path
        )
        assert r["status"] == "ok", r
        log = AuditLog(tmp_path / f"audit_{sc.id}.db")
        for call_id in {row["call_id"] for row in log.list_calls(limit=200)}:
            for row in log.for_call(call_id):
                if row["actor"] == "policy" and row["type"] == "decide":
                    seen.add((row["payload"]["intent"], row["payload"]["reason"]))
        log.close()
    assert len(seen) > 10
    missing = sorted((i, r) for i, r in seen if reason_key(Intent(i), r) not in REASON_TEXT)
    assert missing == []


def test_eval_shards_cover_every_scenario_once() -> None:
    ids = [sc.id for sc in generate(100, 7)]
    assert len(ids) == 100
    ks = param_values(test_every_reason_code_in_100_seed_oracle_eval_has_text, "k")
    assert_partition(ids, [shard(ids, k, EVAL_SHARDS) for k in ks])


def test_counter_without_offer_total_omits_the_amount() -> None:
    """Carry-over 22.5: no "(that value)" when the engine gave no offer total."""
    from app.domain.actions import Action, Phase
    from app.domain.facts import Fact

    pct = Fact(id="counter_pct", kind="pct", value=4900, visibility="PUBLIC", source="engine")
    bare = Action(
        intent=Intent.COUNTER,
        facts={"counter_pct": pct},
        next_phase=Phase.NEGOTIATE,
        reason="bp=4900",
    )
    text = reason_text(bare, date(2026, 3, 1))
    assert text.startswith("We offer 49%.") and "that value" not in text
    total = Fact(
        id="offer_total", kind="money", value=123_400, visibility="PUBLIC", source="engine"
    )
    full = bare.model_copy(update={"facts": {"counter_pct": pct, "offer_total": total}})
    assert reason_text(full, date(2026, 3, 1)).startswith("We offer 49% ($1,234")
    # Display variant only: the reason code is unchanged.
    assert reason_key(Intent.COUNTER, "bp=4900") == "counter"


# The sentences are written for newcomers, but each key's placeholders are fixed:
# a wording change must not add, drop or swap a fact.
_PLACEHOLDERS_BEFORE: dict[str, set[str]] = {
    "ask_field": {"field_label"},
    "read_back": {"field_label"},
    "clarify_field": {"field_label"},
    "counter": {"counter_pct", "offer_total"},
    "counter_no_total": {"counter_pct"},
    "alt_first_payment_date": {"alt_first_payment_date"},
    "alt_first_payment_date_assumed": {"alt_first_payment_date"},
    "alt_min_payment_cents": {"alt_min_payment_cents"},
    "alt_max_payments": {"alt_max_payments"},
    **{
        k: {"settlement_pct"}
        for k in (
            "confirm",
            "ask_within_offer",
            "rep_firm",
            "counters_exhausted",
            "no_lower_counter",
            "rep_held",
            "terms_revised",
        )
    },
    # Price-ladder moves (COUNTER templates speak the counter).
    "hold": {"counter_pct"},
    "step": {"counter_pct"},
    "final_counter": {"counter_pct"},
    "above_line_warning": {"counter_pct"},
    "above_line_warning_raise": {"counter_pct"},
    "shrinking_step": {"counter_pct"},
}


def test_rewrite_kept_every_key_and_placeholder() -> None:
    fmt = string.Formatter()
    for key, text in REASON_TEXT.items():
        names = {n for _, n, _, _ in fmt.parse(text) if n}
        assert names == _PLACEHOLDERS_BEFORE.get(key, set()), key
    # Reason codes plus one display variant (alt_first_payment_date_assumed);
    # a new code must get a sentence here.
    assert len(REASON_TEXT) == 64


_JARGON = ("ladder", "read back", "read-back", "wrap", "hedged", "engine", "policy", "feasible")


def test_sentences_are_plain_full_sentences() -> None:
    for key, text in REASON_TEXT.items():
        assert text[0].isupper() and text.endswith("."), key
        assert not any(j in text.lower() for j in _JARGON), (key, text)


def test_short_forms_cover_every_reason_and_carry_no_numbers() -> None:
    assert set(REASON_SHORT) == set(REASON_TEXT)
    for key, text in REASON_SHORT.items():
        assert text[0].isupper() and text.endswith("."), key
        assert len(text) <= 60, (key, len(text))
        assert not re.search(r"[0-9{}]", text), key
        assert not any(j in text.lower() for j in _JARGON), (key, text)
    assert reason_short(Intent.COUNTER, "bp=4900") == REASON_SHORT["counter"]
    assert reason_short(Intent.ASK, "max_payments") == REASON_SHORT["ask_field"]
    assert reason_short(Intent.CLOSE, "brand_new_code") is None


def test_step_wording_describes_two_equal_steps() -> None:
    """The ladder's steps are equal halves of the gap, not "small steps"."""
    pct = Fact(id="counter_pct", kind="pct", value=5900, visibility="PUBLIC", source="engine")
    step = Action(
        intent=Intent.COUNTER, facts={"counter_pct": pct}, next_phase=Phase.NEGOTIATE, reason="step"
    )
    text = reason_text(step, _REF)
    assert text.startswith("We move up to 59%")
    assert "two equal steps" in text and "halfway" in text and "our limit" in text
    for key in ("step", "rep_held"):
        assert "small" not in REASON_TEXT[key] and "small" not in REASON_SHORT[key], key
        assert "little" not in REASON_TEXT[key], key
    assert "equal steps" in REASON_SHORT["step"]
    assert "both steps" in REASON_TEXT["rep_held"]


@pytest.mark.parametrize("rep_stated", [True, False])
def test_start_date_alt_reason_does_not_blame_an_assumed_date(rep_stated: bool) -> None:
    """The start date the rep never gave is ours, not "their start date"."""
    from app.agent.policy import _counter_terms_action

    action = _counter_terms_action(
        field="first_payment_date", value=date(2026, 4, 15), effects=[], rep_stated=rep_stated
    )
    text = reason_text(action, _REF)
    assert "April 15" in text
    if rep_stated:
        assert "start date they asked for" in text
    else:
        assert text.startswith("We ask whether payment could start on")
        assert "they asked for" not in text and "their" not in text.lower()
    # The short form is keyed by code only, so it is neutral for both.
    short = reason_short(action.intent, action.reason)
    assert short == "Asked for a start date that fits the client's plan."
    assert "their" not in short.lower()


@pytest.mark.parametrize("rep_stated", [True, False])
@pytest.mark.parametrize(
    ("field", "value", "spoken"),
    [("min_payment_cents", 10000, "$100"), ("max_payments", 5, "5 payments")],
)
def test_min_and_max_term_alt_reasons_never_blame_the_rep(
    field: str, value: int, spoken: str, rep_stated: bool
) -> None:
    """One sentence fits a term the rep stated and one we assumed: no "their"."""
    from app.agent.policy import _counter_terms_action

    action = _counter_terms_action(field=field, value=value, effects=[], rep_stated=rep_stated)
    text = reason_text(action, _REF)
    assert spoken in text
    assert text.startswith("We ask whether")
    assert "their" not in text.lower() and "unaffordable" not in text
    short = reason_short(action.intent, action.reason)
    assert short is not None and "their" not in short.lower()
