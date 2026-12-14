"""The first stage as the app runs it (Phase 75c): warm-up, fallbacks, shared budget.

A fake embedder and an httpx mock stand in for the model files and Jev: nothing is
downloaded or called. Gate and routing rules are in ``test_semantic_stage``.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Sequence
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

import app.agent.nlu.first_stage as fs
from app.agent.nlu import CallContext, analyze
from app.config import Settings
from app.llm.budget import DailyBudget, ModelPrice
from app.main import create_app
from app.store.audit import AuditLog
from tests.wsutil import offline_settings

_OFFER = CallContext(phase="NEGOTIATE", awaiting="price_response", our_last_offer_pct=50.0)
_OK = {
    "answers": {
        "act": {"probabilities": {"respond_to_offer": 0.95, "something_else": 0.05}},
        "fit": {"noul": 0.95},
        "response": {"probabilities": {"accept": 0.02, "reject": 0.98}},
    },
    "usage": {"input_tokens": 1000},
}


class _Flat:
    """Every text gets the same vector, so the awaited act is always in the question."""

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        return np.ones((len(texts), 1))


class _Nlu:
    """Fake ``nlu`` model carrying the stage; counts its calls."""

    def __init__(self, stage: Any) -> None:
        self.first_stage, self.calls = stage, 0

    async def chat_text(self, *_: Any, **__: Any) -> str:
        self.calls += 1
        return '{"acts":[{"type":"stall","quote":"that is not enough"}]}'


def _settings(tmp_path: Any, **over: Any) -> Settings:
    base = {
        "nlu_mode": "llm",
        "nlu_first_stage": "semantic_jev",
        "db_path": str(tmp_path / "app.db"),
        "api_key_pool": {"TYPESAFE_API_KEY": SecretStr("k")},
    }
    return offline_settings().model_copy(update=base | over)


async def _run(settings: Settings, handler: Any, *, make: Any = _Flat, wait: bool = True) -> Any:
    """One rep line through ``analyze``: (gate reason, nlu model calls, Jev audit metas)."""
    metas: list[dict[str, Any]] = []
    stage = fs.AppFirstStage(
        settings, metas.append, make_embedder=make, transport=httpx.MockTransport(handler)
    )
    stage.start()
    if wait and stage._task is not None:
        await asyncio.wait([stage._task])
    llm, log = _Nlu(stage), AuditLog(":memory:")
    await analyze(
        "that is not enough", "We can offer 50%.", None, llm=llm, settings=settings,
        context=_OFFER, audit=log, call_id="c1",
    )  # fmt: skip
    await stage.aclose()
    gate = [r["payload"]["reason"] for r in log.for_call("c1") if r["type"] == "decision_gate"]
    log.close()
    return gate[0], llm.calls, metas


def _never(_: httpx.Request) -> httpx.Response:
    raise AssertionError("no call expected")


async def _slow(_: httpx.Request) -> httpx.Response:
    await asyncio.sleep(5)
    return httpx.Response(200, json=_OK)


def _broken() -> Any:
    raise OSError("no network")


async def test_ready_stage_decides_and_spends_from_the_claude_cap(tmp_path: Any) -> None:
    s = _settings(tmp_path)
    reason, calls, metas = await _run(s, lambda _: httpx.Response(200, json=_OK))
    assert (reason, calls, metas[0]["error"]) == ("gated:respond_to_offer", 0, None)
    cap = DailyBudget(s.db_path, limit_micros=0)
    assert cap.spent_micros() == 42  # 1000 tokens at $0.042 per million
    cap.record(ModelPrice(1_000_000, 0), 5_000_000, 0)  # Claude uses the day up
    cap.close()
    reason, calls, metas = await _run(s.model_copy(), _never)
    assert (reason, calls, metas[0]["error"]) == ("budget_exhausted", 1, "budget exhausted")


@pytest.mark.parametrize(
    ("over", "handler", "kw", "reason"),
    [
        ({}, _never, {"wait": False}, "not_ready"),
        ({"api_key_pool": {}}, _never, {}, "no_key"),
        ({}, _never, {"make": _broken}, "load_failed"),
        ({"claude_daily_budget_usd": 0}, _never, {}, "budget_exhausted"),
        ({"jev_timeout_ms": 100}, _slow, {}, "decision_error"),
        ({}, lambda _: httpx.Response(429), {}, "decision_error"),
        ({}, lambda _: httpx.Response(200, text="?"), {}, "decision_error"),
    ],
)
async def test_every_failure_goes_to_the_nlu_model(
    tmp_path: Any, over: Any, handler: Any, kw: Any, reason: str
) -> None:
    got, calls, _ = await _run(_settings(tmp_path, **over), handler, **kw)
    assert (got, calls) == (reason, 1)


def test_startup_loads_in_the_background(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    release, where = threading.Event(), []

    def slow_load(*, cache_dir: Any) -> _Flat:
        where.append(cache_dir)
        release.wait(10)
        return _Flat()

    monkeypatch.setattr(fs, "FastEmbedder", slow_load)
    llm = _Nlu(None)
    with TestClient(create_app(settings=_settings(tmp_path), llm=llm)) as client:
        assert client.get("/healthz").status_code == 200
        assert llm.first_stage._stage is None
        release.set()
        for _ in range(200):
            if llm.first_stage._stage is not None:
                break
            client.get("/healthz")
        assert llm.first_stage._stage is not None
    assert where == [tmp_path.resolve() / ".cache" / "fastembed"]
