"""``eval.strategy_report``: metrics on a tiny fixed set, and one real offline run."""

from __future__ import annotations

import json
from typing import Any

from eval.strategy_report import STYLES, build_report, call_row, render_json, render_md, run_report
from sim.scenarios import generate


def _result(**over: Any) -> dict[str, Any]:
    return {
        "status": "ok",
        "got_deal": True,
        "escalated": False,
        "agreed_bp": 5000,
        "final_reason": "agreed",
        "turns_to_outcome": 6,
        "counters_spoken": 2,
        "ladder_branches": {"anchor": 1, "hold": 0},
        **over,
    }


def test_metrics_on_three_fixed_calls() -> None:
    sc = generate(1, 7, style="bluffer")[0]
    handoff = {"escalated": True, "final_reason": "above_accept_line", "turns_to_outcome": 3}
    rows = [
        call_row(sc, _result(), line_bp=7500),
        call_row(sc, _result(agreed_bp=6100, turns_to_outcome=9), line_bp=7500),
        # An agreement that was drafted and then handed off is not a settlement.
        call_row(sc, _result(agreed_bp=9900, **handoff), line_bp=7500),
    ]
    report = build_report(rows, meta={"per_style": 3, "seed": 7, "git_sha": "abcdef012"})
    m = report["styles"]["bluffer"]
    assert list(report["styles"]) == ["bluffer"] and report["overall"] == m
    assert (m["n"], m["settled"], m["handoffs"], m["unfinished"]) == (3, 2, 1, 0)
    assert m["settle_rate"] == 2 / 3 and m["handoff_rate"] == 1 / 3
    assert m["avg_settled_bp"] == 5550 and m["median_turns_to_settle"] == 7.5
    assert m["handoff_reasons"] == {"above_accept_line": 1}
    row = "| bluffer | 3 | 2 (66.7%) | 55.5% | 7.5 | 1 (33.3%) | above_accept_line 1 |"
    assert row in render_md(report)
    assert json.loads(render_json(report))["calls"] == rows


async def test_report_runs_every_style_offline_and_repeats() -> None:
    report = await run_report(per_style=2, seed=7)
    assert tuple(report["styles"]) == STYLES
    assert all(m["n"] == 2 and m["unfinished"] == 0 for m in report["styles"].values())
    assert report["styles"]["staller"]["handoffs"] == 2
    assert await run_report(per_style=2, seed=7) == report
