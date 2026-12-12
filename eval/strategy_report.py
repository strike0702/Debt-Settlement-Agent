"""Offline report on how well the price strategy does, per haggle style.

CLI: ``uv run python -m eval.strategy_report --per-style 200 --seed 7 --out DIR``
(200 per style takes about 15 s).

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
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, get_args

from app.domain.negotiation import accept_line_bp
from app.llm.client import make_client
from eval.metrics import wilson_interval
from eval.run_eval import _build_settings, _git_sha, run_one_scenario
from sim.haggle import HaggleStyle
from sim.scenarios import Scenario, generate

STYLES: tuple[HaggleStyle, ...] = get_args(HaggleStyle)

# Settings that shape the price ladder, recorded so two reports can be compared.
_STRATEGY_SETTINGS = (
    "anchor_ratio",
    "concession_factor",
    "accept_line_pct_of_max_bp",
    "max_counters",
    "max_turns",
    "max_same_question",
    "max_no_progress_turns",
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


async def run_report(per_style: int, seed: int) -> dict[str, Any]:
    """Play ``per_style`` calls per style on the offline path and build the report."""
    settings = _build_settings(profile="offline", nlg="template", nlu="oracle")
    llm = make_client(settings)
    rows: list[dict[str, Any]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="strategy_audit_") as tmp:
            for style in STYLES:
                for sc in generate(per_style, seed, style=style):
                    result = await run_one_scenario(
                        sc,
                        settings=settings,
                        llm=llm,
                        sim_phrasing="template",
                        audit_dir=Path(tmp),
                    )
                    line = (
                        None
                        if sc.true_max_bp is None
                        else accept_line_bp(sc.true_max_bp, settings.accept_line_pct_of_max_bp)
                    )
                    rows.append(call_row(sc, result, line_bp=line))
    finally:
        await llm.aclose()
    meta = {
        "per_style": per_style,
        "seed": seed,
        "git_sha": _git_sha(),
        "settings": {k: getattr(settings, k) for k in _STRATEGY_SETTINGS},
    }
    return build_report(rows, meta=meta)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: run, print the table, write both files to ``--out``."""
    p = argparse.ArgumentParser(description="Offline price-strategy report per rep haggle style")
    p.add_argument("--per-style", type=int, default=200, metavar="N")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--out", type=Path, required=True, metavar="DIR")
    args = p.parse_args(argv)
    if args.per_style < 1:
        p.error("--per-style must be at least 1")
    report = asyncio.run(run_report(args.per_style, args.seed))
    md = render_md(report)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "strategy.json").write_text(render_json(report), encoding="utf-8")
    (args.out / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
