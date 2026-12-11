"""Split one long sweep into shards that xdist can run on different workers.

``shard(cases, k, n)`` is every n-th case starting at k, so the n shards partition the
case list: same cases, same seeds, nothing dropped or run twice. Interleaving also
spreads the expensive cases better than contiguous blocks would.

A floor or ratio asserted on a whole sweep does not hold shard by shard, so each shard
records its counts with ``merge_counts`` and the last one to finish gets the totals and
asserts the bound on them. ``assert_partition`` is the check each sharded module runs on
its own shards; case counts stay literal in the tests that own them.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest


def shard[T](cases: Sequence[T], k: int, n: int) -> Sequence[T]:
    """Shard ``k`` of ``n`` (0-based) of ``cases``."""
    if not 0 <= k < n:
        raise ValueError(f"shard {k} of {n}")
    return cases[k::n]


def run_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A directory of this test run that all its xdist workers share."""
    base = tmp_path_factory.getbasetemp()  # <run>/popen-gw<i> in a worker, else <run>
    return base.parent if os.environ.get("PYTEST_XDIST_WORKER") else base


def merge_counts(
    root: Path, sweep: str, k: int, n: int, counts: dict[str, int]
) -> dict[str, int] | None:
    """Record shard ``k``'s counts; the totals once all ``n`` shards did, else None.

    Each shard publishes its file before it looks for the others, so the last one always
    sees them all. None means "not the last", or that only some shards were selected.
    """
    tmp = root / f"{sweep}-{k}.tmp"
    tmp.write_text(json.dumps(counts), encoding="utf-8")
    os.replace(tmp, root / f"{sweep}-{k}.json")
    files = [root / f"{sweep}-{i}.json" for i in range(n)]
    if not all(f.exists() for f in files):
        return None
    total: Counter[str] = Counter()
    for f in files:
        total.update(json.loads(f.read_text(encoding="utf-8")))
    return {key: total[key] for key in counts}


def param_values(test: Any, argname: str) -> list[Any]:
    """The values ``test`` is really parametrized with for the single name ``argname``."""
    for mark in test.pytestmark:
        if mark.name == "parametrize" and mark.args[0] == argname:
            return list(mark.args[1])
    raise LookupError(f"{test.__name__} has no parametrize({argname!r})")


def assert_partition(full: Sequence[str], shards: Sequence[Sequence[str]]) -> None:
    """The shards hold every id of ``full`` exactly once (``full`` has unique ids)."""
    assert len(set(full)) == len(full)
    merged = [i for s in shards for i in s]
    assert len(merged) == len(full)  # no duplicates ...
    assert set(merged) == set(full)  # ... and no gaps
