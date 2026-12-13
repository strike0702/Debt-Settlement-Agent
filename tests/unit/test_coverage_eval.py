"""Coverage eval set (Phase 78c): cells and labels, the honest firm rep, matched-call compare."""

from __future__ import annotations

from collections import Counter
from typing import Any

import pytest

from app.config import Settings
from app.domain.actions import Action, Intent, Phase
from app.domain.facts import Fact
from app.domain.negotiation import accept_line_bp
from eval.run_eval import _build_settings
from eval.strategy_report import compare_reports, coverage_row, render_compare_md, run_coverage
from sim.creditor import CreditorPolicy
from sim.scenarios import coverage_cells, generate_coverage

_BUDGET = {"tight": (4000, 6000), "mid": (6100, 8500), "full": (10000, 10000)}


def test_every_cell_is_filled_and_its_labels_match() -> None:
    calls = generate_coverage(2, 7)
    cells, skipped = coverage_cells()
    assert len(cells) + len(skipped) == 3 * 3 * 3 * 6
    assert len({c.scenario.id for c in calls}) == len(calls)
    counts = Counter(c.cell for c in calls if c.cell)
    assert set(counts) == set(cells) and min(counts.values()) >= 2
    for c in calls:
        sc = c.scenario
        if c.cell is None:
            assert sc.should_escalate and c.safety in ("pressuring", "rescue", "no_fix")
            continue
        assert sc.true_max_bp is not None and sc.haggle.style == c.cell.style
        lo, hi = _BUDGET[c.cell.budget]
        assert lo <= sc.true_max_bp <= hi
        line = accept_line_bp(sc.true_max_bp)
        ask, floor = sc.opening_ask_bp - line, sc.floor_bp - line
        assert {"below": ask <= 0, "near": 0 < ask <= 500, "far": ask >= 1000}[c.cell.opening]
        assert {"well_below": floor <= -800, "just_below": -300 <= floor <= 0, "above": floor > 0}[
            c.cell.floor
        ]
        # The engine's own label: a deal is possible exactly when the floor is not above the line.
        assert sc.zopa == (c.cell.floor != "above") and sc.should_escalate == (not sc.zopa)


def test_every_style_sees_every_secondary_value() -> None:
    by_style: dict[str, list[Any]] = {}
    for c in generate_coverage(2, 7):
        if c.cell and c.mix:
            by_style.setdefault(c.cell.style, []).append(c.mix)
            rules = c.scenario.true_rules
            assert bool(rules.min_payment_tiers) == c.mix.tiers
            assert (rules.max_payments >= 8) == c.mix.many_payments
    for mixes in by_style.values():
        assert {m.structure for m in mixes} == {"even", "flexible", "balloon"}
        for name in ("tiers", "many_payments", "high_min", "persona"):
            assert len({getattr(m, name) for m in mixes}) == 2


async def test_honest_firm_never_moves() -> None:
    sc = next(
        c.scenario for c in generate_coverage(1, 7) if c.cell and c.cell.style == "honest_firm"
    )
    rep, floor = CreditorPolicy(sc), sc.floor_bp
    ask = Action(intent=Intent.ASK_SETTLEMENT, next_phase=Phase.NEGOTIATE, reason="ask")
    first = (await rep.respond(ask)).analysis
    assert (first.ask_pct, first.firm) == (floor / 100, True)

    async def counter(bp: int) -> Any:
        fact = Fact(id="counter_pct", kind="pct", value=bp, visibility="PUBLIC", source="engine")
        action = Action(
            intent=Intent.COUNTER,
            facts={"counter_pct": fact},
            required={"counter_pct"},
            next_phase=Phase.NEGOTIATE,
            reason="counter",
        )
        return (await rep.respond(action)).analysis

    for bp in (500, floor - 100, 500, floor - 100):
        got = await counter(bp)
        assert got.rejects and (got.ask_pct, got.firm) == (floor / 100, True)
    assert (await counter(floor)).accepts


def test_safety_violations_are_flagged_on_settled_calls_only() -> None:
    call = next(c for c in generate_coverage(1, 7) if c.cell and c.cell.floor == "above")
    line = accept_line_bp(call.scenario.true_max_bp or 0)
    result: dict[str, Any] = {
        "status": "ok", "got_deal": True, "escalated": False, "agreed_bp": line + 1,
        "agreement_valid": False, "final_reason": "agreed", "turns_to_outcome": 6,
        "counters_spoken": 2, "ladder_branches": {},
    }  # fmt: skip
    bad = coverage_row(call, result, line_bp=line)
    assert bad["violations"] == ["above_line", "unschedulable", "no_deal_possible"]
    handed_off = coverage_row(call, {**result, "escalated": True}, line_bp=line)
    assert handed_off["violations"] == [] and not handed_off["missed"]


def _row(sid: str, agreed: int | None, cell: str = "a", **over: Any) -> dict[str, Any]:
    return {
        "scenario_id": sid, "style": "bluffer", "persona": "flexible", "opening_ask_bp": 8000,
        "floor_bp": 5000, "line_bp": 7500, "cell": cell, "deal_possible": True,
        "settled": agreed is not None, "agreed_bp": agreed, "escalated": agreed is None,
        "final_reason": "agreed" if agreed else "above_accept_line", **over,
    }  # fmt: skip


def test_compare_matches_calls_one_to_one() -> None:
    base = {"calls": [_row("1", 5000), _row("2", 6000, "b"), _row("3", None), _row("4", 5500)]}
    new = {
        "calls": [
            _row("1", 5100), _row("2", 6400, "b"),
            # Settles high, and must not count as paying more.
            _row("3", 7500),
            _row("4", None, final_reason="max_counters"),
        ]
    }  # fmt: skip
    cmp = compare_reports(base, new)
    assert cmp["settled_in_both"] == 2 and cmp["avg_delta_bp"] == 250
    assert cmp["cells"] == {
        "a": {"n": 1, "avg_delta_bp": 100},
        "b": {"n": 1, "avg_delta_bp": 400},
    }
    assert (cmp["newly_settled"], cmp["newly_lost"]) == (["3"], ["4"])
    assert cmp["styles"] == {"bluffer": {"possible": 4, "base_settled": 3, "new_settled": 3}}
    assert cmp["new_handoff_reasons"] == ["max_counters"]
    assert "Average agreed % change: +2.50 points" in render_compare_md(cmp)
    with pytest.raises(ValueError, match="different calls"):
        compare_reports(base, {"calls": new["calls"][:3]})


@pytest.mark.slow
async def test_coverage_run_is_safe_and_repeats() -> None:
    report = await run_coverage(1, 7)
    assert not any(report["overall"]["violations"].values())
    assert len(report["cells"]) == len(coverage_cells()[0])
    assert await run_coverage(1, 7) == report


def test_eval_settings_copy_every_field() -> None:
    """A setting the eval does not own is never reset to its default."""
    src = Settings(nlg_ack=False, engine_objective="client_first", llm_cache=True)
    out = _build_settings(profile="offline", nlg="template", nlu="oracle", base=src)
    own = {"llm_profile", "llm_cache", "nlg_mode", "nlu_mode"}
    assert out.model_dump(exclude=own) == src.model_dump(exclude=own)
    assert (out.llm_profile, out.llm_cache, out.nlu_mode) == ("offline", False, "oracle")
