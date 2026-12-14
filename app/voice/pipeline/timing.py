"""Per-turn timing of a voice call: one ``turn_timing`` audit row per rep turn.

``TurnTimer`` collects when the rep stopped talking, when Flux said the turn
might be over (eager) and was over, when the NLU finished and when the reply's
first audio frame went out. ``VoiceSession`` feeds it the Flux, VAD and output
marks; ``VoiceTurns`` opens a record at each final transcript and says what
became of the eager turn. It only measures: nothing here changes a turn, and a
row never holds transcript text.

All ``*_ms`` fields count from the estimated end of the rep's speech, taken
from the local VAD when it heard the turn, else from Flux's first eager end of
turn, else from its end of turn (``speech_end_by`` says which). A row is
written when the reply's first audio plays; a reply that never played (barged,
dropped, call over) is written later with ``first_audio_ms`` null.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

# A VAD stop this long before Flux's start of turn still belongs to that turn:
# Flux reports a one-word line ("Correct.") only after it was said.
VAD_EARLY_S = 1.0


@dataclass
class TurnRecord:
    """One rep turn's marks (monotonic seconds) and the fate of its eager turn."""

    eot: float
    start: float | None = None
    speech_end: float | None = None
    eager: float | None = None
    last_eager: float | None = None
    resumes: int = 0
    nlu_done: float | None = None
    replied: bool = False
    eager_result: str = "none"  # used | merged | withdrawn | none
    eager_reason: str = "no_eager_turn"

    def row(self, first_audio: float | None) -> dict[str, Any]:
        """The audit payload: ms from the end of speech, and no text."""
        zero, by = self.eot, "eot"
        if self.speech_end is not None:
            zero, by = self.speech_end, "vad"
        elif self.eager is not None:
            zero, by = self.eager, "eager_eot"

        def ms(t: float | None) -> int | None:
            return None if t is None else round((t - zero) * 1000)

        return {
            "speech_end_by": by,
            "start_ms": ms(self.start),
            "eager_eot_ms": ms(self.eager),
            "last_eager_eot_ms": ms(self.last_eager),
            "resumes": self.resumes,
            "eot_ms": ms(self.eot),
            "nlu_done_ms": ms(self.nlu_done),
            "first_audio_ms": ms(first_audio),
            "eager_used": self.eager_result == "used",
            "eager_merged": self.eager_result == "merged",
            "eager_withdrawn": self.eager_result == "withdrawn",
            "eager_reason": self.eager_reason,
        }


class TurnTimer:
    """Collects a call's turn marks; writes each turn's row through ``audit``."""

    def __init__(
        self,
        audit: Callable[[str, dict[str, Any]], None],
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.audit = audit
        self.clock = clock
        self._start: float | None = None
        self._speech_end: float | None = None
        self._eager: float | None = None
        self._last_eager: float | None = None
        self._eot: float | None = None
        self._resumes = 0
        self._open: list[TurnRecord] = []

    def start_of_turn(self) -> None:
        """Flux heard a new turn start."""
        self._start = self.clock()
        self._eager = self._last_eager = self._eot = None
        self._resumes = 0

    def speech_end(self, ago_s: float = 0.0) -> None:
        """The VAD heard the rep stop, ``ago_s`` before now; the last one counts."""
        self._speech_end = self.clock() - ago_s

    def eager_eot(self) -> None:
        """Flux thinks the turn may be over."""
        self._last_eager = self.clock()
        if self._eager is None:
            self._eager = self._last_eager

    def resumed(self) -> None:
        """Flux took an eager end of turn back."""
        self._resumes += 1

    def end_of_turn(self) -> None:
        """Flux committed the end of the turn."""
        self._eot = self.clock()

    def final(self) -> TurnRecord:
        """A committed transcript starts its turn: open its record."""
        for rec in [r for r in self._open if r.replied]:
            self._write(rec, None)  # its reply never played
        speech_end = self._speech_end
        if speech_end is not None and self._start is not None:
            if speech_end < self._start - VAD_EARLY_S:
                speech_end = None  # left over from an earlier line
        rec = TurnRecord(
            eot=self._eot if self._eot is not None else self.clock(),
            start=self._start,
            speech_end=speech_end,
            eager=self._eager,
            last_eager=self._last_eager,
            resumes=self._resumes,
        )
        self._start = self._speech_end = self._eager = self._last_eager = self._eot = None
        self._resumes = 0
        self._open.append(rec)
        return rec

    def reply_audio(self) -> None:
        """The first audio frame of a reply went out: write the turns it answers."""
        now = self.clock()
        for rec in [r for r in self._open if r.replied]:
            self._write(rec, now)

    def drop(self, rec: TurnRecord) -> None:
        """This turn gets no reply (no NLU provider answered)."""
        if rec in self._open:
            self._write(rec, None)

    def close(self) -> None:
        """The session ended: write what is still open."""
        for rec in list(self._open):
            self._write(rec, None)

    def _write(self, rec: TurnRecord, first_audio: float | None) -> None:
        self._open = [r for r in self._open if r is not rec]
        self.audit("turn_timing", rec.row(first_audio))
