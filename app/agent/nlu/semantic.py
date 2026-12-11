"""Local semantic shortlist: which few acts a rep line is most like (Phase 75b).

``SemanticShortlist.rank`` embeds the line with a small sentence model on the CPU
(``fastembed``, ONNX) and compares it with the example bank
``config/nlu_exemplars.yaml``. Only examples that fit the call ``situation`` count,
so "No." means a rejection after an offer and a goodbye after "anything else?".
The result is a ranking, never an act: ``semantic_stage`` puts the top acts to the
decision model in one question. ``semantic_only`` is the no-model variant, a report
row only.

``fastembed`` is imported, and the model files loaded (downloaded once), only when
``FastEmbedder`` is built: by ``first_stage`` at app startup with the flag on
(files in ``first_stage.embed_cache_dir``), or by an eval (files in ``MODEL_CACHE``,
outside the repo). Tests pass their own ``Embedder``.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.agent.nlu.context import CallContext

MODEL_NAME = "BAAI/bge-small-en-v1.5"
MODEL_CACHE = Path(os.environ.get("DSA_EMBED_CACHE", Path.home() / ".cache/dsa-fastembed"))
BANK_PATH = Path(__file__).resolve().parents[3] / "config/nlu_exemplars.yaml"

Situation = Literal["offer", "price", "field", "readback", "list", "closing", "open"]
# Bank labels that are not one act: always read by the nlu model.
HAIKU_LABELS = frozenset({"rule", "other"})
# The act the agent is waiting for. All but the price make sense in that situation only.
AWAITED: dict[Situation, str] = {
    "offer": "respond_to_offer",
    "price": "price_ask",
    "readback": "readback_reply",
    "list": "list_done",
}
_ONLY_IN: dict[str, Situation] = {a: s for s, a in AWAITED.items() if a != "price_ask"}
_CLOSING_RE = re.compile(r"\banything else\b", re.IGNORECASE)


class Embedder(Protocol):
    """Texts to unit vectors, one row each."""

    def embed(self, texts: Sequence[str]) -> np.ndarray: ...


class FastEmbedder:
    """The local ONNX model; building one loads it (and downloads it the first time)."""

    def __init__(
        self, *, threads: int = 1, local_only: bool = False, cache_dir: Path = MODEL_CACHE
    ) -> None:
        from fastembed import TextEmbedding  # here, so the flag off costs no memory

        self._model = TextEmbedding(
            MODEL_NAME, cache_dir=str(cache_dir), threads=threads, local_files_only=local_only
        )

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Unit vectors, so a dot product is the cosine similarity."""
        vectors = np.array(list(self._model.embed(list(texts))))
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


class ExampleGroup(BaseModel):
    """One block of the bank: example lines for an act, with the situations they fit."""

    model_config = ConfigDict(extra="forbid")

    act: str
    detail: str | None = None
    when: list[Situation] | None = None  # None: every situation
    lines: list[str] = Field(min_length=1)


def load_bank(path: Path = BANK_PATH) -> list[ExampleGroup]:
    """The example bank, validated."""
    return [ExampleGroup.model_validate(g) for g in yaml.safe_load(path.read_text())]


def situation(last_agent_line: str, context: CallContext) -> Situation:
    """What the rep is replying to, from the PUBLIC call context and our last line."""
    if context.awaiting == "readback":
        return "readback"
    if context.collecting is not None:
        return "list"
    if context.phase in ("WRAP", "END") or _CLOSING_RE.search(last_agent_line):
        return "closing"
    if context.awaiting == "price_response":
        return "price" if context.our_last_offer_pct is None else "offer"
    return "field" if context.awaiting == "field" else "open"


@dataclass(frozen=True)
class Ranked:
    """A bank label, its similarity (best example) and that example's detail, if any."""

    act: str
    score: float
    detail: str | None = None


class SemanticShortlist:
    """Ranks bank labels for a line; the bank is embedded once, when this is built."""

    def __init__(self, embedder: Embedder, bank: list[ExampleGroup] | None = None) -> None:
        self._embedder = embedder
        self._rows = [(g, ln) for g in (bank or load_bank()) for ln in g.lines]
        self._vectors = embedder.embed([ln for _, ln in self._rows])

    def rank(self, utterance: str, last_agent_line: str, context: CallContext) -> list[Ranked]:
        """Every label allowed in this situation, best first."""
        where = situation(last_agent_line, context)
        scores = self._vectors @ self._embedder.embed([utterance.strip()])[0]
        best: dict[str, Ranked] = {}
        for (group, _), score in zip(self._rows, scores, strict=True):
            if group.when is not None and where not in group.when:
                continue
            if _ONLY_IN.get(group.act, where) != where:
                continue
            if group.act not in best or score > best[group.act].score:
                best[group.act] = Ranked(group.act, float(score), group.detail)
        return sorted(best.values(), key=lambda r: -r.score)


def semantic_only(ranked: list[Ranked], *, score: float, margin: float) -> Ranked | None:
    """The top label when it is very close and clearly ahead (report row only, no model)."""
    top = ranked[0]
    ahead = top.score - (ranked[1].score if len(ranked) > 1 else 0.0)
    if top.act in HAIKU_LABELS or top.score < score or ahead < margin:
        return None
    return top
