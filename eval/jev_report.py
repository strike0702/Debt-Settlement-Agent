"""Score saved Phase 75 runs offline: Haiku alone, Jev alone, and the two-stage path.

Reads the per-line records ``eval.nlu_corpus`` writes (a ``--first-stage jev`` run
keeps Jev's answers) and makes no call. ``alone_records`` replays Jev with no
gate and no ``nlu`` model: every act at or above 0.5, the top detail, numbers from
code, then the usual ``verify_acts``; a rule act has no value, because Jev gives
none. ``sweep`` re-gates the saved answers at other thresholds and lists the wrong
gated lines, which is how the thresholds were chosen (main corpus only).
CLI: ``python -m eval.jev_report --corpus PATH --haiku REC --two-stage REC
[--labels JSON] [--sweep]``. The report is ``docs/eval/jev_20261212/summary.md``.
"""

from __future__ import annotations

import argparse
import copy
import itertools
import json
import statistics
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from app.agent.nlu import verify_acts
from app.agent.nlu.decision_stage import Answers, Thresholds, gate, make_act
from app.domain.nlu_types import Act
from eval.nlu_corpus import (
    REF,
    act_set,
    expected_terms,
    line_agent_text,
    line_call_context,
    load_corpus,
    predicted_details,
    predicted_flags,
    predicted_terms,
    score,
)

_ACT: TypeAdapter[Any] = TypeAdapter(Act)
_HOSTILITY = 0.8  # Settings.hostility_threshold default
# Price per token in USD, for the cost line only (providers.yaml; TypeSafe's models page).
_HAIKU_IN, _HAIKU_OUT, _JEV_IN = 0.10e-6, 0.50e-6, 0.042e-6


def _answers(rec: dict[str, Any]) -> Answers | None:
    fs = rec.get("first_stage") or {}
    return Answers(fs["acts"], fs["details"]) if fs.get("acts") else None


def _predict(acts: list[Any], line: dict[str, Any]) -> dict[str, Any]:
    """The scored fields for ``acts`` on one corpus line, through ``verify_acts``."""
    out = verify_acts(
        acts, line["text"], context=line_call_context(line),
        last_agent_line=line_agent_text(line), pending_readback=line.get("pending"), ref=REF,
    )  # fmt: skip
    return {
        **predicted_flags(out, _HOSTILITY),
        "stance": out.stance,
        "terms": json.loads(json.dumps(predicted_terms(out), default=str)),
        "details": predicted_details(out),
        "acts": act_set(out.model_acts),
    }


def alone_records(records: list[dict[str, Any]], lines: dict[str, Any]) -> list[dict[str, Any]]:
    """Jev with no gate and no second model; lines a code fast path answered are unchanged."""
    out = copy.deepcopy(records)
    for r in out:
        a = _answers(r)
        if a is None:
            continue
        present = [k for k, p in a.acts.items() if p >= 0.5]
        built = []
        for kind in present:
            act = None if kind in ("rule", "announce_rules") else make_act(
                kind, a, r["text"], ref=REF
            )
            try:
                built += [_ACT.validate_python(act)] if act is not None else []
            except ValidationError:
                continue
        r["predicted"] = _predict(built, lines[r["id"]])
        # Score the types Jev named, also where it could not supply the value.
        r["predicted"]["acts"] = act_set(["state_rule" if k == "rule" else k for k in present])
    return out


def wrong(rec: dict[str, Any], line: dict[str, Any], labels: dict[str, Any]) -> list[str]:
    """What a record got wrong: acts, stance, terms, or a labelled detail."""
    p = rec["predicted"]
    bad = [k for k in ("acts", "stance") if p[k] != (
        act_set(line["acts"]) if k == "acts" else line["stance"])]
    if p["terms"] != expected_terms(line):
        bad.append("terms")
    for k, want in details_expected(line, labels).items():
        got = ("final" if p.get("firm") else "not_final") if k == "firmness" else (
            p.get("details", {}).get(k)
        )
        if got != want:
            bad.append(k)
    return bad


def details_expected(line: dict[str, Any], labels: dict[str, Any]) -> dict[str, str]:
    """Detail labels: firmness / response from the corpus, topic / end_kind from ``labels``."""
    out: dict[str, str] = {}
    if "price_ask" in line["acts"]:
        out["firmness"] = "final" if line.get("firm") else "not_final"
    if line["acts"] == ["respond_to_offer"] and line["stance"] in ("accept", "reject"):
        out["response"] = line["stance"]
    for k in ("topic", "end_kind"):
        if line["id"] in labels.get(k, {}):
            out[k] = labels[k][line["id"]]
    return out


def sweep(records: list[dict[str, Any]], lines: dict[str, Any], labels: dict[str, Any]) -> None:
    """Print coverage and wrong gated lines per threshold pair, from the saved answers."""
    grid = itertools.product(
        (0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9), (0.9, 0.95, 0.97), (0.5, 0.6, 0.7, 0.8, 0.9)
    )
    for clear, strict, absent in grid:
        if absent <= 1 - clear:
            continue
        n, errs = 0, []
        for r in records:
            a = _answers(r)
            if a is None:
                continue
            line = lines[r["id"]]
            limits = Thresholds(clear, strict, absent)
            g = gate(a, r["text"], line_call_context(line), limits, ref=REF)
            if g.acts is None:
                continue
            n += 1
            pred = {"predicted": _predict(list(g.acts.acts), line)}
            bad = wrong(pred, line, labels)
            if bad and bad != ["stance"]:  # stance is a trace label, not an act or detail
                errs.append(f"{r['id']}({g.reason[6:]}:{'/'.join(bad)})")
        print(f"clear={clear} strict={strict} absent={absent} gated={n}/{len(records)} "
              f"wrong={len(errs)} " + " ".join(errs))


def metrics(records: list[dict[str, Any]], lines: dict[str, Any], labels: dict[str, Any]) -> dict:
    """The report's numbers for one arm on one corpus."""
    s = score(copy.deepcopy(records))
    want = got = 0
    for r in records:
        exp = details_expected(lines[r["id"]], labels)
        bad = wrong(r, lines[r["id"]], labels)
        want += len(exp)
        got += sum(k not in bad for k in exp)
    none = [r for r in records if not lines[r["id"]]["acts"]]
    quiet = {r["id"] for r in none} | {r["id"] for r in records if "filler" in r["tags"]}
    ends = [r["id"] for r in records if r["id"] in quiet and r["predicted"]["wants_to_end"]
            and "end_call" not in lines[r["id"]]["acts"]]
    u = [r["usage"] for r in records if r.get("usage")]
    ms = sorted(x["latency_ms"] for x in u)
    jev = sorted(x["jev_ms"] for x in u if "jev_ms" in x)

    def p95(v: list[int]) -> int:
        return v[min(len(v) - 1, int(0.95 * len(v)))]

    cost = sum(x["prompt"] * _HAIKU_IN + x["completion"] * _HAIKU_OUT
               + x.get("jev_prompt", 0) * _JEV_IN for x in u)
    return {
        "n": len(records),
        "acts": round(s["acts"]["exact"], 3),
        "details": f"{got}/{want}",
        "stance": round(s["stance_accuracy"], 3),
        "terms": f"{s['terms']['exact_with_terms']:.3f} (n={s['terms']['n_with_terms']})",
        "filler_false_accepts": s["filler"]["ids"],
        "no_act_read_as_none": f"{sum(not r['predicted']['acts'] for r in none)}/{len(none)}",
        "false_end_call": ends,
        "gated": sum(bool((r.get("first_stage") or {}).get("gated")) for r in records),
        "nlu_p50_p95_ms": [statistics.median(ms), p95(ms)],
        "jev_p50_p95_ms": [statistics.median(jev), p95(jev)] if jev else None,
        "usd_per_line": round(cost / max(len(u), 1), 6),
        "usd": round(cost, 4),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI: print the three arms as JSON, or the threshold sweep."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus", type=Path, required=True)
    ap.add_argument("--haiku", type=Path)
    ap.add_argument("--two-stage", type=Path, required=True)
    ap.add_argument("--labels", type=Path)
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--skip-tag", help="leave out lines with this tag (e.g. repeat)")
    args = ap.parse_args(argv)
    lines = {ln["id"]: ln for ln in load_corpus(args.corpus)
             if args.skip_tag not in ln.get("tags", [])}
    labels = json.loads(args.labels.read_text()) if args.labels else {}
    two = [r for r in load_corpus(args.two_stage) if r["id"] in lines]
    if args.sweep:
        sweep(two, lines, labels)
        return 0
    arms = {"jev_alone": alone_records(two, lines), "two_stage": two}
    if args.haiku:
        arms = {"haiku": [r for r in load_corpus(args.haiku) if r["id"] in lines], **arms}
    for name, recs in arms.items():
        print(name, json.dumps(metrics(recs, lines, labels)))
        bad = {r["id"]: wrong(r, lines[r["id"]], labels) for r in recs}
        print("  wrong:", " ".join(f"{i}:{'/'.join(b)}" for i, b in bad.items() if b))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
