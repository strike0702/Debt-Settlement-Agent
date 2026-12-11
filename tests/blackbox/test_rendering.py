"""What code puts into a spoken sentence: money, percent, counts, dates (app.domain.units /
facts)."""

from __future__ import annotations

import random
from datetime import date

import pytest

from app.domain.facts import Fact, FactSet
from app.domain.rule_replies import money_words
from app.domain.units import (
    parse_date,
    parse_money,
    parse_pct,
    render_count,
    render_date,
    render_money,
    render_ordinal,
    render_pct,
)

REF = date(2026, 3, 1)


@pytest.mark.parametrize(
    ("cents", "text"),
    [
        (250000, "$2,500"),
        (250050, "$2,500.50"),
        (5, "$0.05"),
        (100, "$1"),
        (61250, "$612.50"),
        (1010, "$10.10"),
        (123456789, "$1,234,567.89"),
        (2999999999999999, "$29,999,999,999,999.99"),
    ],
)
def test_render_money(cents, text):
    # units.render_money docstring; README "No floating point touches money" (the last case breaks a
    # float)
    assert render_money(cents) == text


def test_money_round_trip():
    # units docstrings: render and parse are inverses, in integer cents
    rng = random.Random(1)
    for c in [rng.randrange(10 ** rng.randint(1, 12)) for _ in range(500)]:
        got = parse_money(render_money(c))
        assert got == c and type(got) is int, f"{c} -> {render_money(c)} -> {got!r}"


@pytest.mark.parametrize("text", ["$1.005", "2500.123"])
def test_parse_money_rejects_a_third_decimal(text):
    # units.parse_money docstring: no silent truncation
    with pytest.raises(ValueError):
        parse_money(text)


@pytest.mark.parametrize(
    ("bp", "text"),
    [(4500, "45%"), (4550, "45.5%"), (4525, "45.25%"), (10000, "100%"), (2900, "29%")],
)
def test_render_pct(bp, text):
    # units.render_pct docstring; 29% is a classic float artefact (0.29 * 100)
    assert render_pct(bp) == text


def test_pct_round_trip_for_every_basis_point():
    # README: percentages are integer basis points
    for bp in range(0, 10001):
        assert parse_pct(render_pct(bp)) == bp, (
            f"{bp} -> {render_pct(bp)} -> {parse_pct(render_pct(bp))}"
        )


@pytest.mark.parametrize(
    ("n", "text"),
    [
        (1, "1st"),
        (2, "2nd"),
        (3, "3rd"),
        (4, "4th"),
        (11, "11th"),
        (12, "12th"),
        (13, "13th"),
        (21, "21st"),
        (22, "22nd"),
        (23, "23rd"),
    ],
)
def test_render_ordinal(n, text):
    # units.render_ordinal docstring
    assert render_ordinal(n) == text


def test_dates_show_the_year_only_when_it_differs():
    # units.render_date / parse_date docstrings
    assert render_date(date(2026, 12, 31), REF) == "December 31"
    assert render_date(date(2027, 1, 31), REF) == "January 31, 2027"
    for d in (date(2026, 4, 5), date(2027, 2, 28)):
        assert parse_date(render_date(d, REF), REF) == d, f"{d}"


def test_count_is_plain_digits():
    # units.render_count docstring
    assert render_count(6) == "6"


@pytest.mark.parametrize(
    ("cents", "text"),
    [
        (19000, "one hundred ninety dollars"),
        (2550, "twenty-five dollars and fifty cents"),  # docstring
        (100, "one dollar"),
        (125000, "one thousand two hundred fifty dollars"),
    ],
)
def test_money_words(cents, text):
    # rule_replies.money_words docstring, singular dollar included
    assert money_words(cents) == text


@pytest.mark.parametrize(
    ("kind", "value", "text"),
    [
        ("money", 61250, "$612.50"),
        ("pct", 4900, "49%"),
        ("count", 1, "1"),
        ("date", date(2027, 1, 31), "January 31, 2027"),
    ],
)
def test_fact_render(kind, value, text):
    # DESIGN ADR 2: code fills placeholders from Fact.render()
    f = Fact(id="x", kind=kind, value=value, visibility="PUBLIC", source="engine")
    assert f.render(REF) == text


def test_fact_set_splits_public_and_private():
    # DESIGN ADR 3: the reply prompt receives PUBLIC facts only
    s = FactSet(facts={})
    s.add(Fact(id="offer_total", kind="money", value=100, visibility="PUBLIC", source="engine"))
    s.add(Fact(id="max_bp", kind="pct", value=200, visibility="PRIVATE", source="engine"))
    assert set(s.public()) == {"offer_total"} and set(s.private()) == {"max_bp"}
