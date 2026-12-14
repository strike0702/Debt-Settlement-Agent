"""Voice turns → the call's orchestrator, the same path the WebSocket ``text`` event takes.

``VoiceTurns`` sits between the Pipecat processors and the call
(``VoiceCall``, implemented by ``app.voice.ws``'s connection). A final Flux
transcript runs ``Orchestrator.on_creditor_text`` and the call emits the reply
as usual (UI events on the socket, sentences to TTS). Played sentences are
acked with ``on_sentence_done``; a barge passes the played ids to
``on_barge_in``, so nothing-heard rollback and fragment merge apply unchanged.

Eager end of turn: Flux's ``EagerEndOfTurn`` may start the turn early, without
emitting it. When the committed transcript says the same words
(``rules.same_words``), that turn is emitted as is, also after a
``TurnResumed`` (Phase 80b): nothing of it was spoken, and its state changes
were computed from exactly those words. The one exception is a barge since it
started, which rolled it back. When the committed transcript only adds words and the early
turn is still in NLU, the added words are merged into it
(``Orchestrator.merge_into_nlu``; NLU reruns on the whole line at once).
Otherwise the early turn is withdrawn (``Orchestrator.withdraw_unheard_turn``:
rolled back, nothing was spoken) and the committed text runs as a fresh turn.

Dangling fragment (Phase 81): a final that stops mid-phrase ("Sixty five percent
is", ``rules.ends_mid_phrase``) is held up to ``DANGLING_WAIT_S`` for the rep to go
on; the next final is joined to it and the two run as one line. Nothing heard:
the turn goes on as it was. An early turn keeps running meanwhile, so the wait
mostly overlaps its NLU.

Each turn's timing and the fate of its early turn go to ``timing.TurnTimer``.
No policy here.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.agent.orchestrator import Orchestrator, Utterance
from app.llm.client import LLMUnavailable
from app.voice.pipeline.rules import ends_mid_phrase, same_words
from app.voice.pipeline.timing import TurnRecord, TurnTimer

# How long a dangling final waits for the rep to speak again. On the 80b call Flux
# reported the second half 0.96 s after it committed the first.
DANGLING_WAIT_S = 1.2
# Once they speak, how long at most for that fragment's final.
DANGLING_FINAL_S = 4.0


class VoiceCall(Protocol):
    """What a voice session needs from the call it joined (see ``app.voice.ws``)."""

    orch: Orchestrator | None

    async def show_creditor(self, text: str) -> None:
        """Send the rep's line to the UI (``transcript``, role creditor)."""

    async def emit(self, utt: Utterance) -> None:
        """Emit a reply: UI events, and its sentences to the voice session."""

    async def ack(self, ids: list[str]) -> None:
        """``on_sentence_done`` plus the UI events the socket sends after an ack."""

    async def barge(self, spoken: list[str]) -> None:
        """``on_barge_in`` plus the UI events the socket sends after a barge."""

    async def nlu_unavailable(self, e: LLMUnavailable) -> None:
        """No NLU provider answered: tell the UI and keep the call alive."""

    def audit(self, event_type: str, payload: dict[str, Any]) -> None:
        """Append a ``voice`` row to the call's audit log."""

    async def voice_state(self, state: str, text: str) -> None:
        """Show the browser what the call is doing (``voice_state``; display only)."""

    async def voice_event(self, payload: dict[str, Any]) -> None:
        """Send the browser an ``agent_sentence_*`` frame (display only)."""

    async def voice_error(self, message: str) -> None:
        """Show a voice message on the UI's error line (``error``)."""


@dataclass
class _Early:
    """A turn started on an eager end of turn, not emitted yet."""

    text: str
    task: asyncio.Task[Utterance]
    resumed: bool = False
    barged: bool = False  # a barge since it started: the orchestrator dropped it
    done: float | None = None  # when its reply was ready (monotonic)


@dataclass
class _Hold:
    """A dangling final waiting for the rest of its phrase."""

    started: asyncio.Event = field(default_factory=asyncio.Event)  # the rep speaks again
    ended: asyncio.Event = field(default_factory=asyncio.Event)  # their next final came
    more: str = ""


class VoiceTurns:
    """Runs final / eager transcripts and heard / barge signals against one call."""

    def __init__(self, call: VoiceCall, *, eager: bool) -> None:
        self.call = call
        self.eager = eager
        self.timer = TurnTimer(call.audit)
        self._early: _Early | None = None
        self._hold: _Hold | None = None

    def on_rep_started(self) -> None:
        """Flux heard the rep start talking: a held fragment waits for their final."""
        if self._hold is not None:
            self._hold.started.set()

    def on_eager(self, text: str) -> None:
        """Start the turn on Flux's likely-final transcript (held, not emitted)."""
        orch = self.call.orch
        if not self.eager or orch is None or self._early is not None or not text.strip():
            return
        if self._hold is not None:
            return  # the rest of a held line: it runs joined, on its final
        early = _Early(text, asyncio.create_task(orch.on_creditor_text(text)))

        def done(_task: asyncio.Task[Utterance]) -> None:
            early.done = time.monotonic()

        early.task.add_done_callback(done)
        self._early = early
        self.call.audit("eager_turn", {"text": text[:200]})

    def on_resumed(self) -> None:
        """Flux heard more after the eager end of turn; the final's words decide."""
        if self._early is not None:
            self._early.resumed = True

    async def on_final(self, text: str) -> None:
        """Run the committed turn and emit its reply."""
        orch = self.call.orch
        if orch is None or not text.strip():
            return
        if self._hold is not None:
            self._hold.more = f"{self._hold.more} {text}".strip()
            self._hold.started.set()
            self._hold.ended.set()
            return
        text = await self._whole_phrase(text)
        rec = self.timer.final()
        early, self._early = self._early, None
        await self.call.show_creditor(text)
        try:
            utt = await self._turn(orch, text, early, rec)
        except LLMUnavailable as e:
            self.timer.drop(rec)
            await self.call.nlu_unavailable(e)
            return
        ready = early.done if early is not None and rec.eager_result == "used" else None
        rec.nlu_done = (ready or time.monotonic()) - _after_nlu_s(utt)
        rec.replied = True
        await self.call.emit(utt)

    async def _whole_phrase(self, text: str) -> str:
        """``text``, joined with the rep's next final when it stops mid-phrase."""
        while ends_mid_phrase(text):
            hold = self._hold = _Hold()
            try:
                await asyncio.wait_for(hold.started.wait(), DANGLING_WAIT_S)
                await asyncio.wait_for(hold.ended.wait(), DANGLING_FINAL_S)
            except TimeoutError:
                pass
            finally:
                self._hold = None
            self.call.audit(
                "dangling_fragment",
                {"text": text[:200], "joined": hold.more[:200] or None},
            )
            if not hold.more:
                break
            text = f"{text} {hold.more}"
        return text

    async def _turn(
        self, orch: Orchestrator, text: str, early: _Early | None, rec: TurnRecord
    ) -> Utterance:
        if early is None:
            return await orch.on_creditor_text(text)
        suffix = _suffix(early.text, text)
        if early.barged:
            reason = "barged"
        elif same_words(early.text, text):
            reason = "nlu_failed"
            with contextlib.suppress(LLMUnavailable):
                utt = await early.task
                rec.eager_result = "used"
                rec.eager_reason = "same_words_after_resume" if early.resumed else "same_words"
                return utt
        elif suffix:
            reason = "words_added"
            if not early.task.done():
                # The rep went on after the eager end of turn: rerun NLU on the whole
                # line now rather than finish the stale turn and redo it.
                with contextlib.suppress(LLMUnavailable):
                    merged = await orch.merge_into_nlu(suffix)
                    if merged is not None:
                        self.call.audit("eager_merged", {"suffix": suffix[:200]})
                        rec.eager_result, rec.eager_reason = "merged", reason
                        return merged
        else:
            reason = "words_changed"
        if reason != "nlu_failed":
            with contextlib.suppress(LLMUnavailable):
                await early.task
            await orch.withdraw_unheard_turn()
        rec.eager_result, rec.eager_reason = "withdrawn", reason
        self.call.audit(
            "eager_withdrawn",
            {"early": early.text[:200], "final": text[:200], "reason": reason},
        )
        return await orch.on_creditor_text(text)

    async def on_played(self, sid: str) -> None:
        """A sentence's audio finished playing: ack it."""
        await self.call.ack([sid])

    async def on_barge(self, heard: list[str]) -> None:
        """The rep barged in: keep what was fully played, drop the rest."""
        if self._early is not None:
            self._early.barged = True
        await self.call.barge(heard)

    async def aclose(self) -> None:
        """Drop an early turn still running when the session ends."""
        early, self._early = self._early, None
        if early is not None:
            early.task.cancel()
            await asyncio.gather(early.task, return_exceptions=True)
        self.timer.close()


def _suffix(early: str, final: str) -> str:
    """The words ``final`` adds after ``early`` when it starts with them, else ''."""
    parts = final.split()
    n = len(early.split())
    if n >= len(parts) or not same_words(" ".join(parts[:n]), early):
        return ""
    return " ".join(parts[n:])


def _after_nlu_s(utt: Utterance) -> float:
    """Seconds the turn spent after its NLU (engine, policy, wording)."""
    timings = getattr(utt, "timings", None) or {}
    return sum(timings.get(k, 0.0) for k in ("engine_ms", "policy_ms", "nlg_ms")) / 1000
