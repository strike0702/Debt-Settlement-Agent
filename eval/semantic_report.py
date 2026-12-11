"""Tune and score the semantic shortlist + one Jev question (Phase 75b).

``--probe OUT`` asks Jev about every main-corpus line (no Haiku, 6 at a time) and
saves the rankings and answers; ``--sweep REC`` re-gates them at other thresholds and
lists the wrong decisions, which is how the thresholds were chosen (main corpus only).
``--report`` compares two ``eval.nlu_corpus`` runs of the same lines, Haiku alone and
``--first-stage semantic_jev``, and adds the "semantic only" row (the local ranking
decides, else Haiku's saved answer). ``--fetch`` only downloads the embedding model,
``--footprint`` measures its load time, memory and time per line, and ``--jev-probe N``
the round trip of N short lines to Jev (under $0.01 for 20). Those two use the app's
settings and model directory and need no dev package: the server check
(Phase 75c). Scoring is ``eval.jev_report``'s.
CLI: ``python -m eval.semantic_report --corpus PATH ...``.
Report: ``docs/eval/jev_20261212_75b/summary.md``.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import itertools
import json
import statistics
import time
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from app.agent.nlu.context import CallContext
from app.agent.nlu.decision_stage import (
    _DETAIL_OF,
    KEY_ENV,
    PRICE,
    DecisionStage,
    GateResult,
    _price_fields,
)
from app.agent.nlu.first_stage import embed_cache_dir, rss_mb
from app.agent.nlu.semantic import FastEmbedder, Ranked, SemanticShortlist, semantic_only
from app.agent.nlu.semantic_stage import (
    ChoiceAnswers,
    ChoiceThresholds,
    _numbers,
    build_choice_request,
    choice_gate,
    route,
)
from app.config import get_settings
from app.domain.nlu_types import Act
from app.llm.budget import DailyBudget, usd_to_micros
from eval.first_stage import BUDGET_PATH, CAP_USD, StageRecorder, make_stage
from eval.jev_report import _HAIKU_IN, _HAIKU_OUT, _JEV_IN, _predict, metrics, wrong
from eval.nlu_corpus import REF, line_agent_text, line_call_context, load_corpus

Rec = dict[str, Any]
_ACT: TypeAdapter[Any] = TypeAdapter(Act)


async def probe(lines: list[Rec], concurrency: int = 6) -> list[Rec]:
    """Jev's answers for every line, also those ``route`` would send to Haiku."""
    stage = make_stage(get_settings(), lambda _: None, kind="semantic_jev")
    stage.limits = ChoiceThresholds(skip_margin=9.0)  # type: ignore[attr-defined]
    rec, sem = StageRecorder(stage), asyncio.Semaphore(concurrency)

    async def one(ln: Rec) -> Rec:
        async with sem:
            await rec.read(ln["text"], line_agent_text(ln), line_call_context(ln), ref=REF)
            return {"id": ln["id"], "text": ln["text"], "first_stage": rec.take()}

    out = list(await asyncio.gather(*(one(ln) for ln in lines)))
    await stage.aclose()
    return out


def _ranked(rec: Rec) -> list[Ranked]:
    return [Ranked(*r) for r in rec["first_stage"]["ranked"]]


def regate(rec: Rec, limits: ChoiceThresholds) -> GateResult:
    """The saved answers of one line through ``route`` and ``choice_gate`` at ``limits``."""
    fs = rec["first_stage"]
    acts, reason = route(_ranked(rec), rec["text"], fs["situation"], limits, ref=REF)
    if not acts or "choice" not in fs:
        return GateResult(None, reason or fs["reason"])
    answers = ChoiceAnswers(fs["choice"], fs["fit"], fs["details"])
    return choice_gate(answers, rec["text"], limits, ref=REF)


def _errors(acts: list[Any], line: Rec, labels: Rec) -> list[str]:
    bad = wrong({"predicted": _predict(acts, line)}, line, labels)
    return [] if bad == ["stance"] else bad  # stance is a trace label, not an act or detail


def sweep(recs: list[Rec], lines: dict[str, Rec], labels: Rec) -> None:
    """Print decided, skipped and wrong lines for each threshold set."""
    grid = itertools.product((0.5, 0.6, 0.7, 0.8, 0.9), (0.8, 0.9), (0.2, 0.4, 0.6))
    for clear, strict, fit in grid:
        limits = ChoiceThresholds(
            clear=clear, strict=strict, fit=fit, fit_strict=max(fit, 0.6), skip_margin=0.03
        )
        n, skipped, errs = 0, 0, []
        for r in recs:
            if not r["first_stage"]:
                continue
            g = regate(r, limits)
            skipped += g.reason.startswith("skip:")
            if g.acts is None:
                continue
            n += 1
            if bad := _errors(list(g.acts.acts), lines[r["id"]], labels):
                errs.append(f"{r['id']}({g.reason[6:]}:{'/'.join(bad)})")
        print(f"clear={clear} strict={strict} fit={fit} decided={n} skipped={skipped} "
              f"wrong={len(errs)} " + " ".join(errs))


def semantic_only_records(
    two: list[Rec], haiku: dict[str, Rec], lines: dict[str, Rec], *, score: float, margin: float
) -> list[Rec]:
    """The ranking decides when it is very sure, else Haiku's record; times added up."""
    out = []
    for r in two:
        rec = copy.deepcopy(haiku[r["id"]])
        fs = r.get("first_stage")
        if fs:
            rec["first_stage"] = {"gated": False, "embed_ms": fs["embed_ms"]}
            act = _semantic_act(_ranked(r), r["text"], score, margin)
            if act is not None:
                rec["predicted"] = _predict([act], lines[r["id"]])
                rec["usage"] = {"latency_ms": 0, "prompt": 0, "completion": 0}
                rec["first_stage"]["gated"] = True
        out.append(rec)
    return out


def _semantic_act(ranked: list[Ranked], text: str, score: float, margin: float) -> Any | None:
    top = semantic_only(ranked, score=score, margin=margin)
    if top is None:
        return None
    act: Rec = {"type": top.act, "quote": text.strip()}
    if top.act in _DETAIL_OF:
        default = {"question": "other", "hostility": "mild", "price_ask": "counter"}
        act[_DETAIL_OF[top.act][1]] = top.detail or default.get(top.act, "goodbye")
    numbers = _numbers(text, REF)
    if top.act == "price_ask":
        price = _price_fields(numbers)
        if price is None:
            return None
        act |= price
    elif numbers:
        return None
    return _ACT.validate_python(act)


def _quantiles(values: list[float], digits: int | None = None) -> list[float] | None:
    """``[p50, p95]``."""
    v = sorted(values)
    if not v:
        return None
    return [round(statistics.median(v), digits), round(v[int(0.95 * (len(v) - 1))], digits)]


def nlu_ms(rec: Rec) -> float:
    """Embedding + Jev + Haiku time of one line.

    Not ``wall_ms``: that also holds the eval client's wait for its 50-a-minute request
    limit, which only a run where every line calls Haiku reaches (about 300 ms a line).
    """
    return rec["usage"]["latency_ms"] + (rec.get("first_stage") or {}).get("embed_ms", 0)


def arm(recs: list[Rec], lines: dict[str, Rec], labels: Rec) -> Rec:
    """One arm's figures; time and cost over the lines no code fast path answered."""
    live = [r for r in recs if r["stance_source"] != "fast_path"]
    m = metrics(recs, lines, labels)
    out = {k: m[k] for k in ("n", "acts", "details", "stance", "terms", "filler_false_accepts")}
    u = [r["usage"] for r in live]
    cost = sum(x["prompt"] * _HAIKU_IN + x["completion"] * _HAIKU_OUT
               + x.get("jev_prompt", 0) * _JEV_IN for x in u)
    fs = [r.get("first_stage") or {} for r in live]
    out |= {
        "live_lines": len(live),
        "decided_without_haiku": sum(bool(f.get("gated")) for f in fs),
        "asked_jev": sum("jev_ms" in x for x in u),
        "nlu_p50_p95_ms": _quantiles([nlu_ms(r) for r in live]),
        "wall_p50_p95_ms": _quantiles([r["wall_ms"] for r in live]),
        "embed_ms": _quantiles([f["embed_ms"] for f in fs if "embed_ms" in f], 1),
        "jev_ms": _quantiles([x["jev_ms"] for x in u if "jev_ms" in x]),
        "haiku_ms": _quantiles(
            [x["latency_ms"] - x.get("jev_ms", 0) for x in u if x["prompt"]]
        ),
        "usd_per_line": round(cost / len(live), 7),
        "usd": round(cost, 4),
    }
    return out


def _bank_label(act: str) -> str:
    return {"state_rule": "rule", "announce_rules": "rule", "unclear": "other"}.get(act, act)


def recall(two: list[Rec], lines: dict[str, Rec], k: int) -> Rec:
    """How often every true act, and at least one, is among the top ``k`` labels."""
    every = some = top1 = n = 0
    for r in two:
        if not r.get("first_stage"):
            continue
        got = [x.act for x in _ranked(r)][:k]
        want = {_bank_label(a) for a in r["expected"]["acts"]} or {"other"}
        n += 1
        every += want <= set(got)
        some += bool(want & set(got))
        top1 += got[0] in want
    return {"n": n, "top1": top1, f"any_in_top{k}": some, f"all_in_top{k}": every}


def report(args: argparse.Namespace, lines: dict[str, Rec], labels: Rec) -> None:
    """Print every figure of the summary for one corpus."""
    haiku = {r["id"]: r for r in load_corpus(args.haiku)}
    two = load_corpus(args.two_stage)
    only = semantic_only_records(two, haiku, lines, score=args.score, margin=args.margin)
    for name, recs in (("haiku", list(haiku.values())), ("semantic_jev", two),
                       ("semantic_only", only)):
        print(name, json.dumps(arm(recs, lines, labels)))
        bad = {r["id"]: wrong(r, lines[r["id"]], labels) for r in recs}
        print("  wrong:", " ".join(f"{i}:{'/'.join(b)}" for i, b in bad.items() if b))
    new_ends = [r["id"] for r in two if r["predicted"]["wants_to_end"]
                and not haiku[r["id"]]["predicted"]["wants_to_end"]
                and "end_call" not in lines[r["id"]]["acts"]]
    print("false end_call Haiku alone has not:", new_ends)
    print("shortlist", json.dumps(recall(two, lines, ChoiceThresholds().k)))
    reasons: dict[str, int] = {}
    bands: dict[str, list[int]] = {}
    for r in two:
        fs = r.get("first_stage")
        if not fs:
            continue
        reasons[fs["reason"]] = reasons.get(fs["reason"], 0) + 1
        if "choice" in fs:
            act, p = max(fs["choice"].items(), key=lambda kv: kv[1])
            want = [_bank_label(a) for a in r["expected"]["acts"]]
            ok = act in want if act != "something_else" else not want or want == ["other"]
            lo = next(b for b in (0.95, 0.9, 0.8, 0.6, 0.0) if p >= b)
            bands.setdefault(f">={lo}", []).append(ok)
    print("reasons", json.dumps(dict(sorted(reasons.items(), key=lambda kv: -kv[1]))))
    print("confidence vs right act",
          {b: f"{sum(v)}/{len(v)}" for b, v in sorted(bands.items(), reverse=True)})


def footprint() -> None:
    """What the model costs on this machine: files, load time, memory, time per line."""
    where = embed_cache_dir(get_settings())
    cached = where.is_dir() and any(where.rglob("*.onnx"))
    before, t = rss_mb(), time.perf_counter()
    short = SemanticShortlist(FastEmbedder(cache_dir=where))
    note = "" if cached else " (with the download; run again for the load alone)"
    print(f"model files: {where}")
    print(f"load and embed the examples: {time.perf_counter() - t:.1f} s{note}")
    ms = []
    cpu, lines = time.process_time(), load_corpus()
    for ln in lines:
        t = time.perf_counter()
        short.rank(ln["text"], line_agent_text(ln), line_call_context(ln))
        ms.append((time.perf_counter() - t) * 1e3)
    cpu_ms = (time.process_time() - cpu) / len(lines) * 1e3
    print(f"embedding per line ({len(lines)} lines): p50/p95 {_quantiles(ms, 1)} ms, "
          f"cpu {cpu_ms:.1f} ms")
    print(f"memory: +{rss_mb() - before:.0f} MB, process now {rss_mb():.0f} MB")


# Fixed short lines for the round-trip probe: no eval line, nothing scored.
_PROBE_LINES = ("That is fine with us.", "No, that is not enough.", "Who makes the final call?",
                "Let me look at the file.", "Say that again please?")
_PROBE_ACTS = ["respond_to_offer", "question", "stall", "repeat_request"]


async def jev_probe(n: int) -> None:
    """Round trip of ``n`` real-sized Jev requests, one at a time on one connection."""
    s = get_settings()
    keys = s.api_keys(KEY_ENV)
    if not keys:
        raise SystemExit(f"--jev-probe needs {KEY_ENV}")
    metas: list[Rec] = []
    BUDGET_PATH.parent.mkdir(parents=True, exist_ok=True)
    stage = DecisionStage(
        keys[0][1], budget=DailyBudget(BUDGET_PATH, limit_micros=usd_to_micros(CAP_USD)),
        on_call=metas.append, timeout_s=5.0,
    )  # fmt: skip
    ctx = CallContext(phase="NEGOTIATE", awaiting="price_response", our_last_offer_pct=50.0)
    for i in range(n):
        line = _PROBE_LINES[i % len(_PROBE_LINES)]
        body = build_choice_request(line, "We can offer 50 percent.", ctx, _PROBE_ACTS)
        await stage._ask(body, ChoiceAnswers.parse)
    await stage.aclose()
    ok = [m for m in metas if not m["error"]]
    ms = [m["latency_ms"] for m in ok]
    cost = PRICE.cost_micros(sum(m["prompt_tokens"] for m in ok), 0) / 1e6
    print(f"jev: {len(ok)}/{n} answered, round trip p50/p95 {_quantiles(ms)} ms, "
          f"first (new connection) {round(metas[0]['latency_ms'])} ms, "
          f"over the app's {s.jev_timeout_ms} ms limit: {sum(m > s.jev_timeout_ms for m in ms)}, "
          f"cost ${cost:.4f}")
    if errors := sorted({m["error"] for m in metas if m["error"]}):
        print("errors:", errors)


def main(argv: list[str] | None = None) -> int:
    """CLI: see the module docstring."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, default=Path("tests/nlu_corpus.jsonl"))
    ap.add_argument("--labels", type=Path)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--footprint", action="store_true")
    ap.add_argument("--jev-probe", type=int, default=0, metavar="N")
    ap.add_argument("--probe", type=Path)
    ap.add_argument("--sweep", type=Path)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--haiku", type=Path)
    ap.add_argument("--two-stage", type=Path)
    ap.add_argument("--score", type=float, default=0.80)
    ap.add_argument("--margin", type=float, default=0.08)
    args = ap.parse_args(argv)
    lines = {ln["id"]: ln for ln in load_corpus(args.corpus)}
    labels = json.loads(args.labels.read_text()) if args.labels else {}
    if args.fetch:
        FastEmbedder()
    if args.footprint:
        footprint()
    if args.jev_probe:
        asyncio.run(jev_probe(args.jev_probe))
    if args.probe:
        recs = asyncio.run(probe(list(lines.values())))
        args.probe.write_text("".join(json.dumps(r) + "\n" for r in recs))
    if args.sweep:
        sweep(load_corpus(args.sweep), lines, labels)
    if args.report:
        report(args, lines, labels)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
