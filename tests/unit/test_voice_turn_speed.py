"""Phase 80b: the eager turn survives a resume when the words match, and turn timing rows.

Uses the real orchestrator (scripted readings, no model) where state matters,
and a fake one where only the choice between keep and withdraw does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.agent.orchestrator import Orchestrator
from app.voice.pipeline.rules import same_words
from app.voice.pipeline.timing import TurnTimer
from app.voice.pipeline.turns import VoiceTurns
from eval.voice import metrics
from tests.unit.test_unheard_barge import _ASK, _ladder, _orch, _to_first_counter
from tests.unit.test_voice_pipeline import CountingOrch, FakeCall


class OracleOrch:
    """The real orchestrator, every rep line read as the same firm ask (no NLU model)."""

    def __init__(self, orch: Orchestrator) -> None:
        self._orch = orch

    def __getattr__(self, name: str) -> Any:
        return getattr(self._orch, name)

    async def on_creditor_text(self, text: str) -> Any:
        return await self._orch.on_creditor_text(text, oracle=_ASK)


def _timing(call: FakeCall) -> list[dict[str, Any]]:
    return [p for kind, p in call.rows if kind == "turn_timing"]


async def test_resumed_eager_turn_with_the_same_words_is_kept_and_counted_once(
    tmp_path: Path,
) -> None:
    for name in ("plain", "eager"):
        (tmp_path / name).mkdir()
    plain, _ = _orch(tmp_path / "plain")
    orch, _ = _orch(tmp_path / "eager")
    await _to_first_counter(plain)
    await _to_first_counter(orch)
    want = await plain.on_creditor_text("Seventy percent.", oracle=_ASK)

    call = FakeCall(OracleOrch(orch))
    turns = VoiceTurns(call, eager=True)
    turns.on_eager("Seventy percent")
    turns.on_resumed()
    await turns.on_final("Seventy percent.")

    [utt] = call.emitted
    assert [t for _, t in utt.sentences] == [t for _, t in want.sentences]
    # State is what one plain turn leaves, and the reply can still be acked.
    assert _ladder(orch) == _ladder(plain)
    assert orch.session.pending is not None
    assert list(orch.session.pending.sentence_ids) == [sid for sid, _ in utt.sentences]
    lines = [e for e in orch.audit.for_call(orch.session.call_id) if e["type"] == "utterance"]
    assert [e["payload"]["text"] for e in lines].count("Seventy percent") == 1
    assert "Seventy percent." not in [e["payload"]["text"] for e in lines]
    assert not [r for r in call.rows if r[0] == "eager_withdrawn"]

    turns.timer.reply_audio()
    [row] = _timing(call)
    assert row["eager_used"] and row["eager_reason"] == "same_words_after_resume"


@pytest.mark.parametrize(
    ("early", "final", "reason"),
    [
        ("Even payment", "Even payments.", "words_changed"),
        ("Eighty five percent.", "I'm at eighty five percent.", "words_changed"),
        ("We can do 65 percent", "We can do 55 percent.", "words_changed"),
        # A changed digit before added words must not be merged onto the old number.
        ("We can do 65 percent", "We can do 55 percent, no lower.", "words_changed"),
        ("We can do it", "We can do it in May.", "words_added"),
    ],
)
async def test_eager_turn_is_withdrawn_when_the_words_differ(
    early: str, final: str, reason: str
) -> None:
    call = FakeCall(CountingOrch())
    turns = VoiceTurns(call, eager=True)
    turns.on_eager(early)
    await turns.on_final(final)
    assert call.orch.turns == [early, final] and call.orch.withdrawn == 1
    row = {"early": early, "final": final, "reason": reason}
    assert ("eager_withdrawn", row) in call.rows


async def test_eager_turn_barged_before_the_final_is_not_emitted() -> None:
    call = FakeCall(CountingOrch())

    async def barge(_heard: list[str]) -> None:
        return None

    call.barge = barge  # type: ignore[method-assign]
    turns = VoiceTurns(call, eager=True)
    turns.on_eager("Yes that works")
    turns.on_resumed()
    await turns.on_barge([])
    await turns.on_final("Yes, that works.")
    assert [u.sentences[0][0] for u in call.emitted] == ["s2"]


def test_same_words_ignores_only_case_and_outer_punctuation() -> None:
    assert same_words("Can I list the various options", "Can I list the various options?")
    assert same_words("Yes that\u2019s it", "yes, that's it.")
    assert not same_words("65%", "65")
    assert not same_words("$1,200", "$1200")
    assert not same_words("about .50", "about 50")


def test_turn_timing_row_counts_from_the_end_of_speech() -> None:
    now = 100.0
    rows: list[dict[str, Any]] = []
    timer = TurnTimer(lambda kind, row: rows.append({"kind": kind, **row}), clock=lambda: now)

    def at(t: float) -> None:
        nonlocal now
        now = t

    timer.start_of_turn()
    at(102.2)
    timer.speech_end(ago_s=0.2)
    at(102.3)
    timer.eager_eot()
    timer.resumed()
    at(103.0)
    timer.eager_eot()
    at(103.5)
    timer.end_of_turn()
    rec = timer.final()
    rec.nlu_done, rec.replied = 104.5, True
    at(105.0)
    timer.reply_audio()
    assert rows == [
        {
            "kind": "turn_timing", "speech_end_by": "vad", "start_ms": -2000,
            "eager_eot_ms": 300, "last_eager_eot_ms": 1000, "resumes": 1, "eot_ms": 1500,
            "nlu_done_ms": 2500, "first_audio_ms": 3000, "eager_used": False,
            "eager_merged": False, "eager_withdrawn": False, "eager_reason": "no_eager_turn",
        }
    ]  # fmt: skip

    # A reply that never played is still one row, written by the next final.
    at(110.0)
    timer.start_of_turn()
    at(111.0)
    timer.end_of_turn()
    timer.final().replied = True
    timer.final()
    timer.close()
    assert [r["first_audio_ms"] for r in rows] == [3000, None, None]
    assert rows[1]["speech_end_by"] == "eot" and rows[1]["start_ms"] == -1000


def test_harness_counts_what_became_of_eager_turns() -> None:
    audit = [{"type": t, "payload": p} for t, p in [
        ("eager_turn", {}), ("eager_turn", {}), ("eager_turn", {}),
        ("eager_merged", {}), ("eager_withdrawn", {"reason": "words_changed"}),
    ]]  # fmt: skip
    got = metrics.eager_counts(audit, [{"kind": "turn_resumed"}, {"kind": "ack"}])
    assert (got["eager_used"], got["eager_merged"], got["eager_withdrawn"]) == (1, 1, 1)
    assert got["eager_withdrawn_why"] == "words_changed 1"
    assert (got["turns_resumed"], got["acks_played"]) == (1, 1)
