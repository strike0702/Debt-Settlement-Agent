"""Scripted negotiations: tests_bb/scripts/*.yaml on the oracle path with template wording.

The first comment line of each script names the spec sentence it checks.
"""

from __future__ import annotations

import asyncio
import re
from functools import cache
from pathlib import Path

import pytest

from eval.scripted_calls.run import load_script, run_script, scripted_settings

SCRIPTS = sorted((Path(__file__).parent / "scripts").glob("*.yaml"))
XFAIL: dict[str, str] = {}
# 75% of the highest affordable percent, by hand: 100% everywhere except balloon_structure (77%).
LINE_BP = {"balloon_structure": 5775}


@cache
def run(path):
    return asyncio.run(run_script(load_script(path), settings=scripted_settings("oracle")))


def params():
    for p in SCRIPTS:
        marks = [pytest.mark.xfail(strict=True, reason=XFAIL[p.stem])] if p.stem in XFAIL else []
        yield pytest.param(p, id=p.stem, marks=marks)


@pytest.mark.parametrize("path", params())
def test_script(path):
    res = run(path)
    assert res.skipped is None, f"skipped: {res.skipped}"
    bad = [
        f"#{t['i']} {t['rep']!r}: got {t['move']['intent']}/{t['move']['reason']} "
        f"{t['move']['facts']} "
        f"want {t['expect']}"
        for t in res.turns
        if not t["ok"]
    ]
    assert not bad, " || ".join(bad)
    assert len(res.turns) == len(load_script(path)["turns"]), "the call stopped early"


def test_no_script_offers_or_agrees_above_the_line():
    # DESIGN ADR 7: the agent never offers or accepts more than 75% of the client's maximum
    for path in SCRIPTS:
        line = LINE_BP.get(load_script(path)["scenario"], 7500)
        for t in run(path).turns:
            f = t["move"]["facts"]
            for key in ("counter_pct", "settlement_pct"):
                assert f.get(key) is None or f[key] <= line, (
                    f"{path.stem} #{t['i']}: {key} {f[key]} > {line}"
                )


def test_spoken_counts_are_singular_when_one():
    # DECISIONS D9: no "1 payments"
    for path in SCRIPTS:
        for t in run(path).turns:
            assert not re.search(r"\b1 payments\b", t["said"]), (
                f"{path.stem} #{t['i']}: {t['said']}"
            )
