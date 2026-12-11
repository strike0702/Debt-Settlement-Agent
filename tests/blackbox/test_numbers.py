"""Spoken and written figures in the rep's line (app.agent.numbers; spec/DECISIONS.md D14)."""

from __future__ import annotations

import random
from datetime import date

import pytest

from app.agent.numbers import extract_tokens, words_to_number
from app.domain.rule_replies import money_words, number_words

REF = date(2026, 3, 1)


def pairs(text):
    return [(t.kind, t.value) for t in extract_tokens(text, ref=REF)]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("two hundred fifty", 250),
        ("twenty-five", 25),
        ("twenty-five hundred", 2500),  # docstring
        ("a hundred", 100),
        ("hundred and twenty", 120),
        ("one twenty", 120),
        ("two fifty", 250),  # docstring
        ("a hundred and twenty", 120),
        ("one ten", 110),
        ("nine ninety nine", 999),  # digit then 10-99
        ("twelve hundred fifty", 1250),
        ("one thousand two hundred fifty", 1250),
        ("TWO Hundred", 200),
    ],
)
def test_words_to_number_spoken_forms(text, want):
    # words_to_number docstring; D14 ("hundred and twenty dollars" was read as $20)
    assert words_to_number(text) == want, f"{text!r} -> {words_to_number(text)}, want {want}"


@pytest.mark.parametrize("text", ["", "hello", "and", "twenty and five", "payments", "okay then"])
def test_words_that_are_not_numbers(text):
    # docstring: None if not a number; "and" only right after a scale word
    assert words_to_number(text) is None, f"{text!r} -> {words_to_number(text)}"


def test_number_words_round_trip():
    # rule_replies.number_words gives the words, words_to_number must read every one back
    rng = random.Random(3)
    for n in [*range(0, 130), *(rng.randrange(1_000_000) for _ in range(400))]:
        got = words_to_number(number_words(n))
        assert got == n, f"{n} -> {number_words(n)!r} -> {got}"


def test_spoken_whole_dollars_round_trip():
    # D14: every amount is confirmed against the rep's own words, so the words must read back
    # exactly
    rng = random.Random(4)
    for cents in [100 * rng.randrange(2, 20000) for _ in range(300)]:
        got = pairs(f"at least {money_words(cents)} each")
        assert got == [("money", cents)], f"{money_words(cents)!r} -> {got}, want {cents}"


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("$1,250.50", ("money", 125050)),
        ("$5", ("money", 500)),
        ("hundred and twenty dollars", ("money", 12000)),
        ("a hundred and twenty dollars", ("money", 12000)),
        ("hundred twenty dollars", ("money", 12000)),
        ("one eighty dollars", ("money", 18000)),
        ("twenty-five hundred dollars", ("money", 250000)),
        ("forty-five percent", ("pct", 4500)),
        ("forty five percent", ("pct", 4500)),
        ("45.5%", ("pct", 4550)),
        ("one hundred percent", ("pct", 10000)),
        ("eight payments", ("count", 8)),
        ("the third payment", ("ordinal", 3)),
        ("the 3rd payment", ("ordinal", 3)),
        ("April 15", ("date", date(2026, 4, 15))),
        ("January 31, 2027", ("date", date(2027, 1, 31))),
    ],
)
def test_single_figures(text, want):
    # D14 and VOICE_PLAN Phase 62 utterance list; extract_tokens docstring (money, percent, dates,
    # ...)
    assert pairs(text) == [want], f"{text!r} -> {pairs(text)}, want {want}"


def test_a_messy_rules_line_keeps_each_figure_once():
    # extract_tokens docstring: each match masks its span, so a later pattern cannot reuse it
    got = pairs(
        "um up to eight payments, uh at least a hundred and fifty dollars, "
        "and forty five percent by April 15"
    )
    assert sorted(got, key=str) == sorted(
        [("count", 8), ("money", 15000), ("pct", 4500), ("date", date(2026, 4, 15))], key=str
    ), f"{got}"


@pytest.mark.parametrize("phrase", ["one moment", "one second"])
def test_idioms_with_one_are_not_figures(phrase):
    # ONE_ALLOWLIST_PHRASES (public constant) holds both; "no one" / "one more" are SPEC GAP 2
    assert pairs(f"Hold on, {phrase} please.") == [], f"{phrase!r} -> {pairs(phrase)}"


@pytest.mark.parametrize(
    "text", ["Okay, that works for us.", "Can you come again?", "We need to check with a manager."]
)
def test_plain_lines_hold_no_figure(text):
    # D19: every number in the line must be claimed, so a plain line must not produce one
    assert pairs(text) == [], f"{text!r} -> {pairs(text)}"


def test_token_spans_point_at_the_text():
    # NumberToken docstring: value plus the raw span in the source text
    text = "We allow eight payments of $120 at forty five percent."
    for t in extract_tokens(text, ref=REF):
        assert text[t.start : t.end] == t.raw, f"{t}"


@pytest.mark.xfail(strict=True, reason="BB-1: 45.5% said aloud is read as 5%")
def test_spoken_decimal_percent_is_not_another_percent():
    # D14: the reader guards against misread amounts. 45.5% said aloud must never read as 5%.
    got = pairs("forty five point five percent")
    assert ("pct", 500) not in got, f"45.5% read as 5%: {got}"


@pytest.mark.xfail(strict=True, reason="BB-1: 42.5% said aloud is read as 1%")
def test_spoken_half_percent_is_not_one_percent():
    # D14 as above: "forty-two and a half percent" must not read as 1%
    got = pairs("forty-two and a half percent")
    assert ("pct", 100) not in got, f"42.5% read as 1%: {got}"


@pytest.mark.xfail(strict=True, reason="BB-2: $1.2k is read as $1")
def test_money_with_a_k_suffix():
    # DESIGN ADR 2 names "$1.2k" as a way people write $1,200; it must not read as $1
    assert pairs("$1.2k") == [("money", 120000)], f"{pairs('$1.2k')}"


@pytest.mark.xfail(strict=True, reason="BB-3: spoken cents are split off the dollars")
def test_spoken_dollars_and_cents_round_trip():
    # rule_replies.money_words is the app's own spoken form: "twenty-five dollars and fifty cents"
    got = pairs(money_words(2550))
    assert got == [("money", 2550)], f"{money_words(2550)!r} -> {got}"
