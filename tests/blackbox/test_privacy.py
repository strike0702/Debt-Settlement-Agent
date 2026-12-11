"""The rep stream never carries a client figure (spec/DESIGN.md ADR 3; DECISIONS D8, D13)."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain.scenario import SCENARIOS_ROOT, load_scenario
from tests.wsutil import (
    ack_all,
    as_acts,
    leaked_private_values,
    make_client,
    recv_until,
    scripted_easy_deal,
    turn,
)

SCENARIOS = sorted(p.name for p in SCENARIOS_ROOT.iterdir() if (p / "meta.json").exists())
OPERATOR_ONLY_KEYS = {
    "max_bp",
    "curve",
    "program_fee_cents",
    "bank_fee_cents",
    "balance_cents",
    "additional_funds",
    "min_cushion_cents",
    "shortfall_cents",
    "infeasible_reason",
    "cushion",
}


def private_values(scenario, cushion=0):
    """Client money straight from the fixture files: balance, draft, fees (and the cushion)."""
    sc = load_scenario(SCENARIOS_ROOT / scenario)
    fee = round(sc.program_fee_pct * 10000) * sc.original_balance_cents // 10000
    cents = {
        sc.client.current_balance_cents,
        sc.client.draft_amount_cents,
        fee,
        sc.bank_fee_cents,
        cushion,
    }
    return {("money", c) for c in cents if c}


def private_keys(node, path=""):
    """Paths of operator-only keys that hold a value."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in OPERATOR_ONLY_KEYS and v not in (None, [], {}):
                yield f"{path}.{k}={v}"
            yield from private_keys(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from private_keys(v, f"{path}[{i}]")


def autoplay(tmp_path, scenario, view, **start):
    with (
        make_client(tmp_path) as client,
        client.websocket_connect(f"/ws/call/bb-{scenario}?view={view}") as ws,
    ):
        ws.send_json(
            {
                "type": "start",
                "scenario_id": scenario,
                "autoplay": True,
                "autoplay_pause_ms": 0,
                **start,
            }
        )
        return recv_until(ws, lambda f: f["type"] == "autoplay_done", limit=4000)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_rep_stream_of_a_whole_call_leaks_nothing(tmp_path, scenario):
    # ADR 3: ?view=rep drops the curve, max_bp, fees, balances, rescue amounts and private audit
    # rows
    frames = autoplay(tmp_path, scenario, "rep", min_cushion_cents=12300)
    assert len(frames) > 10, f"only {len(frames)} frames"
    types = {f["type"] for f in frames}
    assert "turn_trace" not in types, "the operator trace reached the rep"
    assert not [f for f in frames if f["type"] == "audit" and f["private"]], (
        "a private audit row reached the rep"
    )
    keys = [k for f in frames for k in private_keys(f, f["type"])]
    assert not keys, f"operator-only fields: {keys[:5]}"
    leaks = leaked_private_values(frames, private_values(scenario, 12300), ref=date.today())
    assert not leaks, f"private values: {leaks[:5]}"


def test_operator_stream_does_carry_them(tmp_path):
    # ADR 3: ?view=operator gets everything. Shows that the checks above can find a leak.
    frames = autoplay(tmp_path, "easy_deal", "operator", min_cushion_cents=12300)
    assert any(f["type"] == "turn_trace" for f in frames)
    assert [k for f in frames for k in private_keys(f, f["type"])]
    assert leaked_private_values(frames, private_values("easy_deal", 12300), ref=date.today())


def test_typed_call_on_the_rep_view_leaks_nothing(tmp_path):
    # ADR 3 and 4: the same check on a typed call with client acks, through to the agreement
    with (
        make_client(tmp_path) as client,
        client.websocket_connect("/ws/call/bb-typed?view=rep") as ws,
    ):
        frames = scripted_easy_deal(ws)
    assert not [k for f in frames for k in private_keys(f, f["type"])]
    assert leaked_private_values(frames, private_values("easy_deal"), ref=date.today()) == []


def test_private_question_gets_no_figure(tmp_path):
    # ADR 3: asked for the client's money, the agent refuses and says no number at all
    with (
        make_client(tmp_path) as client,
        client.websocket_connect("/ws/call/bb-ask?view=rep") as ws,
    ):
        ws.send_json({"type": "start", "scenario_id": "easy_deal"})
        ack_all(ws, turn(ws))
        line = "How much does the client have in the account?"
        ws.send_json(
            as_acts(
                {
                    "type": "text",
                    "text": line,
                    "oracle": {"acts": [{"type": "ask_private_info", "quote": line}]},
                }
            )
        )
        frames = turn(ws)
    said = " ".join(f["text"] for f in frames if f["type"] == "say")
    assert said and not any(c.isdigit() for c in said), f"{said!r}"
