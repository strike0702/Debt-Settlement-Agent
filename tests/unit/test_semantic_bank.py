"""The example bank (Phase 75b) holds no line from any eval set, even lightly edited.

Normalised text and character trigrams are always checked; the embedding check
(cosine >= 0.95) runs where the model files are already cached and never downloads.
Bare "yes" / "no" replies are exempt: the phase asks for "No." in each call
situation, and a one-word reply belongs to no eval set. Failures name the bank
line and the eval file, not the eval line (held-out sets stay unread).
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

from app.agent.nlu.semantic import BANK_PATH, MODEL_CACHE, FastEmbedder, load_bank
from eval.nlu_corpus import load_corpus

_ROOT = BANK_PATH.parents[1]
_EXEMPT = {"yes", "no"}
_NEAR = 0.95


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("'", "")))


def _eval_lines() -> list[tuple[str, str]]:
    """``(file, rep line)`` for every NLU corpus, held-out set and scripted call."""
    files = sorted(_ROOT.glob("tests/nlu_*.jsonl"))
    out = [(p.name, ln["text"]) for p in files for ln in load_corpus(p)]
    scripts: list[Path] = sorted((_ROOT / "eval/scripted_calls/scripts").glob("*.yaml"))
    for p in scripts:
        out += [(p.name, str(t["rep"])) for t in yaml.safe_load(p.read_text())["turns"]]
    assert len(files) >= 8 and len(scripts) >= 20
    return out


def _bank() -> list[str]:
    return [ln for g in load_bank() for ln in g.lines if _norm(ln) not in _EXEMPT]


def _trigrams(text: str) -> Counter[str]:
    padded = f"  {_norm(text)}  "
    return Counter(padded[i : i + 3] for i in range(len(padded) - 2))


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    dot = sum(n * b[k] for k, n in a.items())
    return dot / (sum(n * n for n in a.values()) * sum(n * n for n in b.values())) ** 0.5


def test_no_eval_line_in_the_bank_by_text() -> None:
    rows = [(f, _norm(t), _trigrams(t)) for f, t in _eval_lines()]
    found = {
        (line, f)
        for line in _bank()
        for f, text, grams in rows
        if _norm(line) == text or _cosine(_trigrams(line), grams) >= _NEAR
    }
    assert not found, sorted(found)


def test_no_eval_line_in_the_bank_by_meaning() -> None:
    if not any(MODEL_CACHE.glob("**/*.onnx")):
        pytest.skip("embedding model not cached (python -m eval.semantic_report --fetch)")
    model = FastEmbedder(local_only=True)
    bank, rows = _bank(), _eval_lines()
    sims = model.embed(bank) @ model.embed([t for _, t in rows]).T
    found = {(bank[i], rows[j][0]) for i, j in zip(*(sims >= _NEAR).nonzero(), strict=True)}
    assert not found, sorted(found)
