"""The app's first stage: builds ``SemanticJevStage`` in the background and fronts it.

With ``NLU_FIRST_STAGE=semantic_jev``, ``app.main`` puts one ``AppFirstStage`` on
the LLM client at startup and calls ``start``, which loads the embedding model
(downloading it the first time) and embeds the example bank off the event loop.
``read`` is what ``llm_call.analyze`` calls. It never waits for the load: while
loading, after a failed load, with no key, or when Jev fails, is slow or is over
budget, it returns no act and a reason for the audit, so the ``nlu`` model reads
the line as it does with the flag off.

Jev spend counts against ``CLAUDE_DAILY_BUDGET_USD``, in the same per-day row as
the Claude NLU. Evals build their stage in ``eval.first_stage``, with no warm-up.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import resource
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.agent.nlu.decision_stage import KEY_ENV, GateResult
from app.agent.nlu.semantic import Embedder, FastEmbedder, SemanticShortlist
from app.agent.nlu.semantic_stage import SemanticJevStage
from app.config import Settings
from app.llm.budget import DailyBudget, usd_to_micros

# uvicorn's own logger: the app sets up no logging, so INFO elsewhere is not shown.
_log = logging.getLogger("uvicorn.error")


def embed_cache_dir(s: Settings) -> Path:
    """``embed_cache_dir``, else ``.cache/fastembed/`` beside the database file."""
    if s.embed_cache_dir:
        return Path(s.embed_cache_dir)
    return Path(s.db_path).resolve().parent / ".cache" / "fastembed"


def rss_mb() -> float:
    """This process's resident memory now (Linux), or its peak so far (elsewhere)."""
    with contextlib.suppress(OSError):
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024 if sys.platform == "darwin" else 1024)


class AppFirstStage:
    """``llm.first_stage`` in the app; see the module docstring."""

    def __init__(
        self,
        settings: Settings,
        on_call: Callable[[dict[str, Any]], Any] | None,
        *,
        make_embedder: Callable[[], Embedder] | None = None,
        **stage_kw: Any,
    ) -> None:
        self._settings = settings
        self._on_call = on_call
        self._make_embedder = make_embedder or (
            lambda: FastEmbedder(cache_dir=embed_cache_dir(settings))
        )
        self._stage_kw = stage_kw
        self._stage: SemanticJevStage | None = None
        self._task: asyncio.Task[None] | None = None
        self._reason = "not_ready"  # why ``read`` has no stage to ask

    def start(self) -> None:
        """Begin loading in the background (nothing to load without a key)."""
        if not self._settings.api_keys(KEY_ENV):
            self._reason = "no_key"
            _log.warning("NLU first stage: %s is not set; the nlu model reads every line", KEY_ENV)
            return
        self._task = asyncio.get_running_loop().create_task(self._load())
        self._task.add_done_callback(self._loaded)

    def _loaded(self, task: asyncio.Task[None]) -> None:
        """Report a failed load (download, disk, model); calls go on without the stage."""
        if not task.cancelled() and (error := task.exception()) is not None:
            self._reason = "load_failed"
            _log.warning("NLU first stage: the embedding model did not load", exc_info=error)

    async def _load(self) -> None:
        before, start = rss_mb(), time.perf_counter()
        shortlist = await asyncio.to_thread(lambda: SemanticShortlist(self._make_embedder()))
        s = self._settings
        self._stage = SemanticJevStage(
            s.api_keys(KEY_ENV)[0][1],
            shortlist=shortlist,
            budget=DailyBudget(s.db_path, limit_micros=usd_to_micros(s.claude_daily_budget_usd)),
            on_call=self._on_call,
            timeout_s=s.jev_timeout_ms / 1000,
            **self._stage_kw,
        )
        _log.info(
            "NLU first stage ready: loaded in %.1f s, memory +%.0f MB",
            time.perf_counter() - start, rss_mb() - before,
        )  # fmt: skip

    async def read(self, *args: Any, **kw: Any) -> GateResult:
        """``SemanticJevStage.read``, or no act and the reason there is nothing to ask."""
        if self._stage is None:
            return GateResult(None, self._reason)
        return await self._stage.read(*args, **kw)

    async def aclose(self) -> None:
        """Stop loading, close the HTTP client and the budget connection."""
        if self._task is not None:
            self._task.cancel()
            await asyncio.wait([self._task])
        if self._stage is not None:
            await self._stage.aclose()
            self._stage.budget.close()
