"""Eval wiring for the first stages: ``--first-stage jev`` (Phase 75) | ``semantic_jev`` (75b).

``make_stage`` builds a ``DecisionStage`` or a ``SemanticJevStage`` (which loads the
local embedding model and warms it up) from the environment key with its own
small spend cap (a ``DailyBudget`` in ``eval/results``, so eval spend never counts
against the demo's day). ``StageRecorder`` keeps each task's last gate result,
which the corpus runner and scripted calls store per line. ``FirstStageClient``
puts a stage next to an LLM client, where ``app.agent.nlu.analyze`` looks for it.
Used by ``eval.nlu_corpus`` and ``eval.scripted_calls``; scoring of the saved
answers is in ``eval.jev_report`` and ``eval.semantic_report``. The app builds its own
stage (``app.agent.nlu.first_stage``).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.agent.nlu.decision_stage import KEY_ENV, PROVIDER, DecisionStage, GateResult
from app.agent.nlu.semantic import FastEmbedder, SemanticShortlist
from app.agent.nlu.semantic_stage import SemanticJevStage
from app.config import Settings
from app.llm.budget import DailyBudget, usd_to_micros

BUDGET_PATH = Path("eval/results/first_stage_budget.db")
CAP_USD = "0.50"


def make_stage(
    settings: Settings, on_call: Callable[[dict[str, Any]], Any], *, kind: str = "jev"
) -> DecisionStage:
    """A live stage; raises ``RuntimeError`` when the key is not set (no call is made)."""
    keys = settings.api_keys(KEY_ENV)
    if not keys:
        raise RuntimeError(f"--first-stage {kind} needs {KEY_ENV}")
    BUDGET_PATH.parent.mkdir(parents=True, exist_ok=True)
    budget = DailyBudget(BUDGET_PATH, limit_micros=usd_to_micros(CAP_USD))
    if kind == "jev":
        return DecisionStage(keys[0][1], budget=budget, on_call=on_call)
    shortlist = SemanticShortlist(FastEmbedder())  # embedding the bank warms the model up
    return SemanticJevStage(keys[0][1], shortlist=shortlist, budget=budget, on_call=on_call)


def is_stage_call(meta: dict[str, Any]) -> bool:
    """True for a decision-model call meta (else it is an LLM call)."""
    return meta.get("provider") == PROVIDER


class StageRecorder:
    """Forwards ``read`` and keeps the calling task's last result (``take`` pops it)."""

    def __init__(self, stage: Any) -> None:
        self._stage = stage
        self._last: dict[int, GateResult] = {}

    async def read(self, *args: Any, **kw: Any) -> GateResult:
        result = await self._stage.read(*args, **kw)
        self._last[id(asyncio.current_task())] = result
        return result

    def take(self) -> dict[str, Any] | None:
        """This task's last result as JSON data, or None when the stage was not asked."""
        r = self._last.pop(id(asyncio.current_task()), None)
        if r is None:
            return None
        a = r.answers
        return {
            "gated": r.acts is not None,
            "reason": r.reason,
            "acts": getattr(a, "acts", None),
            "details": a.details if a else None,
            **({"choice": a.choice, "fit": a.fit} if hasattr(a, "choice") else {}),
            **r.trace,
            **r.usage,
        }


class FirstStageClient:
    """An LLM client with a ``first_stage`` beside it; every other attribute is the client's."""

    def __init__(self, inner: Any, first_stage: Any) -> None:
        self._inner = inner
        self.first_stage = first_stage

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
