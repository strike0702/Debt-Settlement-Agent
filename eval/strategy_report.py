"""Offline report on how well the price strategy does, per haggle style or coverage cell.

CLI: ``uv run python -m eval.strategy_report --per-style 200 --seed 7 --out DIR``
(200 per style takes about 15 s), or ``--coverage [--per-cell 5]`` for the
coverage set. Either takes ``--compare DIR``, an earlier report on the same calls.

For each style (``STYLES``) it plays ``--per-style`` calls from
``sim.scenarios.generate(n, seed, style=...)`` through the offline oracle path
(sim acts as NLU, template wording, no network) and reports settle rate,
average settled percent of the balance, turns to settle, and handoffs by
reason. Every call is a possible deal, so a perfect strategy settles all of
them except the stallers, who never take a number.

It only measures: calls run in ``eval.run_eval.run_one_scenario``, thresholds
stay in ``eval.run_eval``, and whether a price change is adopted is the rule
in ``docs/plan.md``. Writes ``summary.md`` (the table) and ``strategy.json``
(``meta``, ``styles``, ``overall``, ``calls``). ``calls`` holds PRIVATE figures
of synthetic clients (``true_max_bp``); nothing in it is ever spoken.

``--coverage`` plays ``sim.scenarios.generate_coverage`` through the same loop and
adds missed deals, money left on the table (agreed minus the rep's floor) and
safety violations (``VIOLATIONS``), by dimension and by cell (``cells.md`` has one
row per cell). Any violation makes the command exit 1. ``--compare`` matches calls
one to one by id and writes ``compare.md``: price change on calls settled in both
runs, newly settled, newly lost.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, get_args

from app.domain.negotiation import accept_line_bp
from app.llm.client import make_client
from eval.metrics import wilson_interval
from eval.run_eval import _build_settings, _git_sha, run_one_scenario
from sim.haggle import HaggleStyle
from sim.scenarios import CoverageCall, Scenario, coverage_cells, generate, generate_coverage

ALL_STYLES: tuple[HaggleStyle, ...] = get_args(HaggleStyle)
# The per-style report keeps the Phase 78 styles, so its "all" row stays comparable.
STYLES: tuple[HaggleStyle, ...] = tuple(s for s in ALL_STYLES if s != "honest_firm")

# Settings that shape the price ladder, recorded so two reports can be compared.
_STRATEGY_SETTINGS = (
    "anchor_ratio",
    "concession_factor",
    "accept_line_pct_of_max_bp",
    "max_counters",
    "max_turns",
    "max_same_question",
    "max_no_progress_turns",
    "warn_before_handoff",
    "label_final_offer",
    "round_counters",
    "shrinking_steps",
    "adaptive_anchor",
    "warn_with_raise",
    "term_trade_when_firm",
)


def call_row(sc: Scenario, result: dict[str, Any], *, line_bp: int | None) -> dict[str, Any]:
    """The part of one ``run_one_scenario`` result this report keeps.

    ``settled`` means an agreement that stood: one drafted and then handed off
    is a handoff. A call that did not complete raises, so no metric hides it.
    """
    if result.get("status") != "ok":
        raise RuntimeError(f"{sc.id}: {result.get('status')}: {result.get('error')}")
    escalated = bool(result["escalated"])
    return {
        "scenario_id": sc.id,
        "style": sc.haggle.style,
        "persona": sc.persona,
        "opening_ask_bp": sc.opening_ask_bp,
        "floor_bp": sc.floor_bp,
        "line_bp": line_bp,
        "true_max_bp": sc.true_max_bp,
        "settled": bool(result["got_deal"]) and not escalated,
        "agreed_bp": result["agreed_bp"],
        "escalated": escalated,
        "final_reason": result["final_reason"],
        "turns": result["turns_to_outcome"],
        "counters_spoken": result["counters_spoken"],
        "ladder_branches": {k: v for k, v in result["ladder_branches"].items() if v},
    }


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Strategy metrics over ``rows`` (one style, or all of them).

    Percent and turns are over settled calls only (None when there are none).
    """
    n = len(rows)
    settled = [r for r in rows if r["settled"]]
    handoffs = [r for r in rows if r["escalated"]]
    reasons = Counter(str(r["final_reason"]) for r in handoffs)
    return {
        "n": n,
        "settled": len(settled),
        "settle_rate": len(settled) / n if n else None,
        "settle_rate_ci95": wilson_interval(len(settled), n),
        "avg_settled_bp": round(statistics.mean(r["agreed_bp"] for r in settled))
        if settled
        else None,
        "median_turns_to_settle": statistics.median(r["turns"] for r in settled)
        if settled
        else None,
        "handoffs": len(handoffs),
        "handoff_rate": len(handoffs) / n if n else None,
        "handoff_reasons": dict(sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))),
        # Neither a deal nor a handoff (turn cap of the eval loop): expected 0.
        "unfinished": n - len(settled) - len(handoffs),
    }


def build_report(rows: list[dict[str, Any]], *, meta: dict[str, Any]) -> dict[str, Any]:
    """The JSON document: per style in ``STYLES`` order, then pooled."""
    return {
        "meta": meta,
        "styles": {
            s: summarise(sub) for s in STYLES if (sub := [r for r in rows if r["style"] == s])
        },
        "overall": summarise(rows),
        "calls": rows,
    }


def render_md(report: dict[str, Any]) -> str:
    """One table, plain enough to read on its own."""
    meta = report["meta"]
    lines = [
        "# Price strategy report",
        "",
        f"{meta['per_style']} calls per style, seed {meta['seed']}, "
        f"code at `{meta['git_sha'][:7]}`. Offline: the sim's own acts replace the language model. "
        "Every call is a possible deal.",
        "",
        "| Rep style | Calls | Settled | Avg settled % of balance | Median turns to settle "
        "| Handed off | Handoff reasons |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, m in [*report["styles"].items(), ("**all**", report["overall"])]:
        bp, turns = m["avg_settled_bp"], m["median_turns_to_settle"]
        reasons = ", ".join(f"{k} {v}" for k, v in m["handoff_reasons"].items())
        lines.append(
            f"| {name} | {m['n']} | {m['settled']} ({m['settle_rate']:.1%}) "
            f"| {'-' if bp is None else f'{bp / 100:.1f}%'} "
            f"| {'-' if turns is None else f'{turns:g}'} "
            f"| {m['handoffs']} ({m['handoff_rate']:.1%}) | {reasons or '-'} |"
        )
    return "\n".join([*lines, ""])


def render_json(report: dict[str, Any]) -> str:
    """Indented JSON with one line per call, so two reports diff call by call."""
    head = json.dumps({k: v for k, v in report.items() if k != "calls"}, indent=1)
    calls = ",\n".join("  " + json.dumps(c) for c in report["calls"])
    return f'{head[:-2]},\n "calls": [\n{calls}\n ]\n}}\n'


VIOLATIONS = ("above_line", "unschedulable", "no_deal_possible")
# Main dimensions first, then the rotated ones; the report has one block for each.
DIMENSIONS = (
    "style",
    "budget",
    "opening",
    "floor",
    "structure",
    "tiers",
    "payments",
    "min_payment",
    "persona",
)


def coverage_row(
    call: CoverageCall, result: dict[str, Any], *, line_bp: int | None
) -> dict[str, Any]:
    """``call_row`` plus the call's cell, dimensions, missed-deal flag and violations.

    ``deal_possible`` is the engine's label, except that a staller never takes a
    number, so no deal with one is possible (or missed).
    """
    sc = call.scenario
    row = call_row(sc, result, line_bp=line_bp)
    possible = not sc.should_escalate and sc.haggle.style != "staller"
    settled = row["settled"]
    broken = {
        "above_line": line_bp is None or (row["agreed_bp"] or 0) > line_bp,
        "unschedulable": result["agreement_valid"] is not True,
        "no_deal_possible": not possible,
    }
    row |= {
        "cell": call.cell.id if call.cell else f"safety/{call.safety}",
        "deal_possible": possible,
        "missed": possible and not settled,
        "violations": [v for v in VIOLATIONS if settled and broken[v]],
    }
    if call.cell and call.mix:
        row |= {
            "budget": call.cell.budget,
            "opening": call.cell.opening,
            "floor": call.cell.floor,
            "structure": call.mix.structure,
            "tiers": "yes" if call.mix.tiers else "no",
            "payments": "many" if call.mix.many_payments else "few",
            "min_payment": "high" if call.mix.high_min else "low",
        }
    return row


def summarise_coverage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """``summarise`` plus possible / missed deals, money left and violations.

    ``avg_left_bp`` is agreed minus the rep's floor over settled calls.
    """
    settled = [r for r in rows if r["settled"]]
    possible = [r for r in rows if r["deal_possible"]]
    missed = sum(r["missed"] for r in rows)
    return {
        **summarise(rows),
        "possible": len(possible),
        "missed": missed,
        "possible_settle_rate": 1 - missed / len(possible) if possible else None,
        "avg_left_bp": round(statistics.mean(r["agreed_bp"] - r["floor_bp"] for r in settled))
        if settled
        else None,
        "violations": {v: sum(v in r["violations"] for r in rows) for v in VIOLATIONS},
    }


def _grouped(rows: Iterable[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
    """Rows by ``row[key]``, in first-seen order."""
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(r[key], []).append(r)
    return out


def build_coverage_report(rows: list[dict[str, Any]], *, meta: dict[str, Any]) -> dict[str, Any]:
    """The coverage JSON: per dimension value, safety block, per cell, then pooled.

    The safety block counts in ``safety`` and ``overall`` only.
    """
    crossed = [r for r in rows if "budget" in r]
    safety = [r for r in rows if "budget" not in r]
    return {
        "meta": meta,
        "dimensions": {
            d: {v: summarise_coverage(sub) for v, sub in _grouped(crossed, d).items()}
            for d in DIMENSIONS
        },
        "safety": {c: summarise_coverage(sub) for c, sub in _grouped(safety, "cell").items()},
        "cells": {c: summarise_coverage(sub) for c, sub in _grouped(crossed, "cell").items()},
        "overall": summarise_coverage(rows),
        "calls": rows,
    }


def _pct(bp: int | None) -> str:
    return "-" if bp is None else f"{bp / 100:.1f}%"


_COVERAGE_HEAD = (
    "Calls | Deal possible | Settled | Missed | Avg settled % | Left on table (points) "
    "| Median turns | Violations | Handoff reasons |"
)


def _coverage_cols(m: dict[str, Any]) -> str:
    turns, left = m["median_turns_to_settle"], m["avg_left_bp"]
    reasons = ", ".join(f"{k} {v}" for k, v in m["handoff_reasons"].items())
    return (
        f"{m['n']} | {m['possible']} | {m['settled']} | {m['missed']} "
        f"| {_pct(m['avg_settled_bp'])} | {'-' if left is None else f'{left / 100:.1f}'} "
        f"| {'-' if turns is None else f'{turns:g}'} | {sum(m['violations'].values())} "
        f"| {reasons or '-'} |"
    )


def render_coverage_md(report: dict[str, Any]) -> str:
    """Totals per dimension, then every cell in a compact grid (one column per style)."""
    meta, cells = report["meta"], report["cells"]
    broken = ", ".join(f"{k} {v}" for k, v in report["overall"]["violations"].items())
    lines = [
        "# Price strategy report: coverage set",
        "",
        f"{meta['per_cell']} calls per cell, {len(cells)} cells, seed {meta['seed']}, "
        f"code at `{meta['git_sha'][:7]}`. Offline: the sim's own acts replace the language model.",
        "",
        f"Safety violations (must be 0): {broken}.",
        "",
        "## Totals",
        "",
        f"| Dimension | Value | {_COVERAGE_HEAD}",
        "|" + "---|" * 11,
    ]
    for d, values in report["dimensions"].items():
        lines += [f"| {d} | {v} | {_coverage_cols(m)}" for v, m in values.items()]
    for name, m in report["safety"].items():
        lines.append(f"| safety block | {name.removeprefix('safety/')} | {_coverage_cols(m)}")
    lines += [
        f"| **all** | | {_coverage_cols(report['overall'])}",
        "",
        "## Cells",
        "",
        "Settled / calls, then the average settled %. **Bold**: a possible deal was missed. "
        "`-`: the combination cannot exist.",
        "",
        "| Budget | Opening | Floor | " + " | ".join(ALL_STYLES) + " |",
        "|" + "---|" * (3 + len(ALL_STYLES)),
    ]
    for slot in dict.fromkeys(c.rsplit("/", 1)[0] for c in cells):
        cols = []
        for style in ALL_STYLES:
            m = cells.get(f"{slot}/{style}")
            if m is None:
                cols.append("-")
                continue
            text = f"{m['settled']}/{m['n']}"
            if m["avg_settled_bp"] is not None:
                text += f", {_pct(m['avg_settled_bp'])}"
            cols.append(f"**{text}**" if m["missed"] else text)
        lines.append(f"| {' | '.join([*slot.split('/'), *cols])} |")
    return "\n".join([*lines, ""])


def render_cells_md(report: dict[str, Any]) -> str:
    """One full row per cell, then the combinations that cannot exist."""
    lines = ["# Coverage cells", "", f"| Cell | {_COVERAGE_HEAD}", "|" + "---|" * 10]
    lines += [f"| {c} | {_coverage_cols(m)}" for c, m in report["cells"].items()]
    lines += ["", "## Skipped combinations", ""]
    lines += [f"- {cell.id}: {why}" for cell, why in coverage_cells()[1]]
    return "\n".join([*lines, ""])


# What must be equal for two rows with one id to be the same call.
_SAME_CALL = ("style", "persona", "opening_ask_bp", "floor_bp", "line_bp")


def compare_reports(base: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """``new`` against ``base``, call by call (the matched-call rule in ``docs/plan.md``).

    Price changes are over calls settled in both runs only. ``ValueError`` when
    the two reports are not about the same calls. Per-style reports have no
    cells, so there the style stands in for the cell.
    """
    old = {r["scenario_id"]: r for r in base["calls"]}
    cur = {r["scenario_id"]: r for r in new["calls"]}
    if old.keys() != cur.keys():
        raise ValueError("the reports hold different calls: use the same set, size and seed")
    for sid, r in cur.items():
        if any(r[k] != old[sid][k] for k in _SAME_CALL):
            raise ValueError(f"{sid} is a different call in the two reports")

    pairs = [(old[sid], r) for sid, r in cur.items()]
    deltas: dict[str, list[int]] = {}
    for a, b in pairs:
        if a["settled"] and b["settled"]:
            deltas.setdefault(b.get("cell", b["style"]), []).append(b["agreed_bp"] - a["agreed_bp"])
    both = [d for ds in deltas.values() for d in ds]
    styles: dict[str, dict[str, int]] = {}
    for a, b in pairs:
        if b.get("deal_possible", True):
            m = styles.setdefault(b["style"], {"possible": 0, "base_settled": 0, "new_settled": 0})
            m["possible"] += 1
            m["base_settled"] += a["settled"]
            m["new_settled"] += b["settled"]
    old_reasons = {a["final_reason"] for a, _ in pairs if a["escalated"]}
    return {
        "settled_in_both": len(both),
        "avg_delta_bp": statistics.mean(both) if both else None,
        "cells": {
            c: {"n": len(ds), "avg_delta_bp": statistics.mean(ds)} for c, ds in deltas.items()
        },
        "newly_settled": [b["scenario_id"] for a, b in pairs if b["settled"] and not a["settled"]],
        "newly_lost": [b["scenario_id"] for a, b in pairs if a["settled"] and not b["settled"]],
        "styles": styles,
        "new_handoff_reasons": sorted(
            {b["final_reason"] for _, b in pairs if b["escalated"]} - old_reasons
        ),
    }


def render_compare_md(cmp: dict[str, Any]) -> str:
    """The comparison in plain words, with every cell whose matched price moved."""

    def points(bp: float | None) -> str:
        return "-" if bp is None else f"{bp / 100:+.2f}"

    moved = {c: m for c, m in cmp["cells"].items() if m["avg_delta_bp"]}
    lines = [
        "# Matched-call comparison",
        "",
        f"- Calls settled in both runs: {cmp['settled_in_both']}. "
        f"Average agreed % change: {points(cmp['avg_delta_bp'])} points.",
        f"- Newly settled: {len(cmp['newly_settled'])}. Newly lost: {len(cmp['newly_lost'])}.",
        f"- New handoff reasons: {', '.join(cmp['new_handoff_reasons']) or 'none'}.",
        "",
        "| Rep style | Deal possible | Settled before | Settled now |",
        "|---|---|---|---|",
        *(
            f"| {s} | {m['possible']} | {m['base_settled']} | {m['new_settled']} |"
            for s, m in cmp["styles"].items()
        ),
        "",
        f"Cells where the matched price moved ({len(moved)} of {len(cmp['cells'])}), "
        "largest rise first:",
        "",
        "| Cell | Matched calls | Change (points) |",
        "|---|---|---|",
        *(
            f"| {c} | {m['n']} | {points(m['avg_delta_bp'])} |"
            for c, m in sorted(moved.items(), key=lambda kv: -kv[1]["avg_delta_bp"])
        ),
    ]
    for title, key in (("Newly settled", "newly_settled"), ("Newly lost", "newly_lost")):
        if cmp[key]:
            lines += ["", f"{title}: {', '.join(cmp[key])}"]
    return "\n".join([*lines, ""])


_RowFn = Callable[[dict[str, Any], int | None], dict[str, Any]]


async def _play(calls: Iterable[tuple[Scenario, _RowFn]]) -> tuple[list[dict[str, Any]], Any]:
    """Run every call on the offline path; ``(rows, settings used)``.

    Each call comes with the function that turns ``(result, line_bp)`` into its row.
    """
    settings = _build_settings(profile="offline", nlg="template", nlu="oracle")
    llm = make_client(settings)
    rows: list[dict[str, Any]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="strategy_audit_") as tmp:
            for sc, to_row in calls:
                result = await run_one_scenario(
                    sc, settings=settings, llm=llm, sim_phrasing="template", audit_dir=Path(tmp)
                )
                line = (
                    None
                    if sc.true_max_bp is None
                    else accept_line_bp(sc.true_max_bp, settings.accept_line_pct_of_max_bp)
                )
                rows.append(to_row(result, line))
    finally:
        await llm.aclose()
    return rows, settings


def _meta(size: dict[str, int], seed: int, settings: Any) -> dict[str, Any]:
    return {
        **size,
        "seed": seed,
        "git_sha": _git_sha(),
        "settings": {k: getattr(settings, k) for k in _STRATEGY_SETTINGS},
    }


async def run_report(per_style: int, seed: int) -> dict[str, Any]:
    """Play ``per_style`` calls per style on the offline path and build the report."""
    rows, settings = await _play(
        (sc, lambda result, line, sc=sc: call_row(sc, result, line_bp=line))
        for style in STYLES
        for sc in generate(per_style, seed, style=style)
    )
    return build_report(rows, meta=_meta({"per_style": per_style}, seed, settings))


async def run_coverage(per_cell: int, seed: int) -> dict[str, Any]:
    """Play the coverage set on the offline path and build its report."""
    rows, settings = await _play(
        (c.scenario, lambda result, line, c=c: coverage_row(c, result, line_bp=line))
        for c in generate_coverage(per_cell, seed)
    )
    return build_coverage_report(rows, meta=_meta({"per_cell": per_cell}, seed, settings))


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: run, print the tables, write the files to ``--out``.

    Returns 1 when a coverage run has a safety violation.
    """
    p = argparse.ArgumentParser(description="Offline price-strategy report per rep haggle style")
    p.add_argument("--per-style", type=int, default=200, metavar="N")
    p.add_argument("--coverage", action="store_true", help="play the coverage set instead")
    p.add_argument("--per-cell", type=int, default=5, metavar="N", help="with --coverage")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--compare", type=Path, metavar="DIR", help="earlier report on the same calls")
    p.add_argument("--out", type=Path, required=True, metavar="DIR")
    args = p.parse_args(argv)
    if args.per_style < 1 or args.per_cell < 1:
        p.error("--per-style and --per-cell must be at least 1")
    base: dict[str, Any] | None = None
    if args.compare:
        # Read first: --out may be the same folder.
        base = json.loads((args.compare / "strategy.json").read_text(encoding="utf-8"))
    start = time.perf_counter()
    if args.coverage:
        report = asyncio.run(run_coverage(args.per_cell, args.seed))
        files = {"summary.md": render_coverage_md(report), "cells.md": render_cells_md(report)}
    else:
        report = asyncio.run(run_report(args.per_style, args.seed))
        files = {"summary.md": render_md(report)}
    took = time.perf_counter() - start
    if base is not None:
        try:
            files["compare.md"] = render_compare_md(compare_reports(base, report))
        except ValueError as e:
            p.error(f"--compare: {e}")
    files["strategy.json"] = render_json(report)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (args.out / name).write_text(text, encoding="utf-8")
        if name.endswith(".md"):
            print(text)
    print(f"{len(report['calls'])} calls in {took:.0f} s")
    return int(any(report["overall"].get("violations", {}).values()))


if __name__ == "__main__":
    sys.exit(main())
