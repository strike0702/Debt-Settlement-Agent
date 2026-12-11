"""Small builders for scripted calls written in Python."""

from __future__ import annotations

import asyncio

from eval.scripted_calls.run import run_script, scripted_settings

RULES = (
    "Up to eight payments, at least $100 each, even payments.",
    [
        {"type": "state_rule", "field": "max_payments", "value": 8, "quote": "eight payments"},
        {"type": "state_rule", "field": "min_payment_cents", "value": 10000, "quote": "$100"},
        {
            "type": "state_rule",
            "field": "payment_structure",
            "value": "even",
            "quote": "even payments",
        },
    ],
)
BALLOON = (
    "Up to six payments, at least $20 each, with a balloon payment at the end.",
    [
        {"type": "state_rule", "field": "max_payments", "value": 6, "quote": "six payments"},
        {"type": "state_rule", "field": "min_payment_cents", "value": 2000, "quote": "$20"},
        {
            "type": "state_rule",
            "field": "payment_structure",
            "value": "balloon",
            "quote": "balloon payment at the end",
        },
    ],
)


def ask(pct, firmness="counter"):
    text = f"{pct}%"
    return (
        f"We need {text}.",
        [{"type": "price_ask", "pct": pct, "quote": text, "firmness": firmness}],
    )


def accept(text="Okay, that works for us."):
    return (text, [{"type": "respond_to_offer", "response": "accept", "quote": text}])


def repeat(text):
    return (text, [{"type": "repeat_request", "quote": text}])


def play(scenario, *turns):
    """Run the lines; returns one ``(intent, reason, facts, said)`` per rep line."""
    script = {
        "name": "bb",
        "scenario": scenario,
        "turns": [
            {"rep": t[0], "oracle": {"acts": t[1], **(t[2] if len(t) > 2 else {})}} for t in turns
        ],
    }
    res = asyncio.run(run_script(script, settings=scripted_settings("oracle")))
    assert res.skipped is None and len(res.turns) == len(turns), f"{res.skipped} {len(res.turns)}"
    return [
        (t["move"]["intent"], t["move"]["reason"], t["move"]["facts"], t["said"]) for t in res.turns
    ]
