"""NLU corpus eval: per-flag precision/recall and term exact-match on live NLU.

Runs every line of ``tests/nlu_corpus.jsonl`` through ``app.agent.nlu.analyze``
(real LLM, ``demo`` profile by default, ``llm_cache=True`` so reruns per model
are free) and scores the post-verified output against the hand labels. Writes
the ``## <LABEL>`` section of ``docs/eval/nlu_corpus.md`` (BEFORE kept above
AFTER) plus raw per-line predictions in
``docs/eval/records/nlu_corpus_<label>.jsonl``.

Each line runs inside ``llm_call_scope("corpus:<id>")`` with an audit hook, so
every LLM call is written to ``--audit-db`` (default
``eval/results/nlu_corpus_audit.db``, git-ignored).

Lines the LLM could not answer (``LLMUnavailable`` or any other error) get one
more try after a backoff. If any line is still unanswered the CLI exits 2,
prints the missing ids and writes no report section: a partial run silently
scores a different denominator (one past run lost 58 lines at concurrency 4).

Each record keeps the repaired stance (``predicted.stance``, what the agent
uses) and the raw LLM stance (``predicted.stance_raw``, parsed from the same
reply before ``repair_stance``), plus which guard rule decided
(``stance_rule``). ``--no-repair-stance`` scores the raw stance instead; with
``--from-records`` it rescores a saved JSONL without any LLM call, so one paid
pass yields both variants. Records also keep the raw LLM ``firm``
flag (``predicted.firm_raw``) and ``has_terms``; ``--from-records
--rescore-guards`` re-runs the current ``repair_stance`` / ``repair_firm`` on
the saved raw values, so a guard change is measured without new calls.
Eval-only: ``app/`` is unchanged.
``--providers`` swaps ``config/providers.yaml`` for this run (like
``eval.run_eval``). Without it, paid ``budgeted: true`` targets (the demo NLU's
Claude) are dropped unless ``--allow-budgeted`` is passed, so the
default ``demo`` profile never spends money by accident; an explicit
``--providers`` file is used as is (that is how approved paid runs are made).

One row must be one model. A fail-over (e.g. the ``demo`` NLU route's 6 s
timeout to the next provider) or a JSON retry on another model would mix
models inside a labelled row, so by default the CLI exits 2 when more than one
``provider/model`` answered (each record's ``answered_by``) and writes no
report section; ``--allow-mixed-models`` writes the row and says so in it.
Fast-path lines (no LLM call) never count as a model.

Lines may also label ``ask_total_cents`` (a dollar-total ask) and
``amount_ambiguous`` (total vs per payment unclear); both score as terms
(``tests/nlu_corpus_amounts.jsonl``).

A line may carry ``context``: the earlier turns, oldest first, as
``{"role": "agent" | "rep", "text": ...}`` (``tests/nlu_corpus_context.jsonl``).
A line with context but no ``agent`` alias replies to the last sentence of its
last agent turn. The shipped NLU prompt has no turn context (measured and
dropped, ``docs/eval/nlu_context_20261013/summary.md``), so by default the
turns are ignored. ``--with-context`` adds them back eval-only, in the exact
form that was measured (``_with_context``: the "Earlier turns" block plus one
system sentence), so ``CONTEXT_ON_P54`` can be reproduced. Lines without
``context`` run exactly as before either way.

The NLU reads acts (the flat schema and ``--schema`` were removed in 71b; the
frozen flat records under ``docs/eval`` stay as they are and still rescore).
Each line gets a PUBLIC call context built from its ``agent`` alias and
``pending`` read-back (``line_call_context``). Flags and the stance label are
read off the verified acts; the act-type set is scored against each line's
``acts`` label (``answer`` / ``state_rule`` / ``rule_item`` count as one). Every
run records per-line NLU latency and prompt / completion tokens of its live
calls; ``--no-cache`` makes every call live.

Not the policy eval (``eval.run_eval``): no orchestrator, no simulator.
CLI: ``python -m eval.nlu_corpus --label BEFORE [--profile demo] [--corpus PATH]
[--providers PATH] [--no-repair-stance] [--from-records PATH [--rescore-guards]]
[--rules-only] [--amount-view] [--allow-mixed-models] [--with-context]``. ``--rules-only`` and
``--amount-view`` make no LLM call: see ``rules_only_records`` and
``amount_view``. ``--first-stage jev | semantic_jev`` (Phases 75, 75b) asks a decision
model before the ``nlu`` model (``eval.first_stage``): each record keeps its answers and
gate reason, ``usage.latency_ms`` is both calls together, ``usage.jev_*`` is its own
share, and ``wall_ms`` times all of ``analyze``.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

# Private helpers are imported read-only to attribute which stance guard fired;
# the eval never changes how the agent repairs stance.
from app.agent.nlu import (
    _INJECTION_RE,
    CallContext,
    VerifiedAnalysis,
    VerifiedTerm,
    _ack_dominant,
    _has_unguarded_accept_phrase,
    _has_unguarded_reject_phrase,
    analyze,
    hostility_floor_hit,
    repair_asks_client_private_info,
    repair_firm,
    repair_stance,
    resolve_amounts,
    verify_acts,
)
from app.config import get_settings
from app.domain.fields import FIELDS_BY_NAME
from app.domain.nlu_types import HOSTILITY_LEVEL
from app.llm.call_audit import audit_llm_calls, llm_call_scope
from app.llm.client import LLMUnavailable, make_client
from app.llm.prompts import format_recent_turns
from app.store.audit import AuditLog
from eval.first_stage import StageRecorder, is_stage_call, make_stage
from eval.run_eval import _DEFAULT_PROVIDERS, without_budgeted

CORPUS_PATH = Path("tests/nlu_corpus.jsonl")
REPORT_PATH = Path("docs/eval/nlu_corpus.md")
CACHE_PATH = "eval/nlu_corpus_cache.db"
AUDIT_PATH = Path("eval/results/nlu_corpus_audit.db")
# One line at a time: free-tier per-key limits (Groq 8K tokens/min, about 7 NLU
# calls a minute) are the bottleneck, and parallel lines only turn into 429s
# and fail-overs to slower models. Raise it only with a multi-key pool.
DEFAULT_CONCURRENCY = 1
RETRY_BACKOFF_S = 30.0
# Optional floor on seconds per live line. With one Groq key (8K tokens/min,
# about 1.3K tokens per NLU call) about 11 s keeps every line on the primary
# model instead of letting the 6 s NLU timeout fail it over to another model,
# which would mix models between runs that are meant to be compared.
REF = date(2026, 4, 1)
# Report rows in reading order; ``Notes`` always goes last. A label not listed
# here goes right after the last row with the same BEFORE/AFTER pair key
# (``_pair_key``), else at the end of the rows, so a new AFTER_Pnn lands next
# to its BEFORE_Pnn instead of after Notes.
SECTION_ORDER = (
    "BEFORE", "AFTER", "DEFAULT_EFFORT", "LOW_EFFORT",
    "FILLER_BEFORE", "FILLER_VETO",
    "BEFORE_P32", "AFTER_P32", "HELDOUT_BEFORE_P32", "HELDOUT_AFTER_P32",
    "REGEX_ONLY_P32", "HELDOUT_REGEX_ONLY_P32",
    "CLAUDE_P37", "CLAUDE_P37_NO_GUARD", "CLAUDE_P37_PROBES",
    "AMOUNTS_P39",
)
NOTES_SECTION = "Notes"

FLAGS = (
    "asks_client_private_info",
    "demands_commitment",
    "firm",
    "wants_to_end",
    "hostility",
)

# Line ``agent`` aliases → the agent line the rep is replying to.
AGENT_LINES: dict[str, str] = {
    "default": "What settlement terms can you accept on this account?",
    "confirm": (
        "Fifty percent works for us. We can schedule four payments totaling "
        "two thousand dollars, starting May first. Does that work?"
    ),
    "counter": "We can offer fifty percent of the balance, which is two thousand dollars.",
    "min_ask": FIELDS_BY_NAME["min_payment_cents"].ask_text,
}


_CONTEXT_ROLES = {"agent": "agent", "rep": "creditor", "creditor": "creditor"}


def line_context(line: dict[str, Any]) -> list[tuple[str, str]]:
    """A line's ``context`` turns as ``(role, text)`` (``rep`` → ``creditor``)."""
    return [(_CONTEXT_ROLES[t["role"]], str(t["text"])) for t in line.get("context", [])]


# The turn-context prompt measured in Phase 54 and not shipped: kept here so
# ``--with-context`` reproduces it exactly.
_CONTEXT_TURNS = 3
_CONTEXT_SENTENCE = (
    'Use earlier turns only to understand references ("it", "that", a bare value\n'
    "answering a question); extract only what the Rep utterance says.\n"
)
_CONTEXT_AFTER = "substring of the utterance.\n"
_CONTEXT_HEADER = "Earlier turns (context only, do not extract from them):\n"


def _with_context(
    messages: list[dict[str, Any]], context: list[tuple[str, str]]
) -> list[dict[str, Any]]:
    """The shipped NLU messages with the measured turn context added (eval only)."""
    system, user = dict(messages[0]), dict(messages[1])
    if _CONTEXT_AFTER not in system["content"] or "Agent last said:" not in user["content"]:
        raise RuntimeError("NLU prompt changed: --with-context no longer fits it")
    system["content"] = system["content"].replace(
        _CONTEXT_AFTER, _CONTEXT_AFTER + _CONTEXT_SENTENCE, 1
    )
    block = _CONTEXT_HEADER + format_recent_turns(context[-_CONTEXT_TURNS:]) + "\n"
    user["content"] = user["content"].replace("Agent last said:", block + "Agent last said:", 1)
    return [system, user, *messages[2:]]


# The call state each ``agent`` alias implies, for the acts prompt's context.
_ALIAS_CONTEXT: dict[str, dict[str, Any]] = {
    "default": {"phase": "DISCOVERY", "awaiting": "none"},
    "confirm": {"phase": "CONFIRM", "awaiting": "price_response", "our_last_offer_pct": 50.0},
    "counter": {"phase": "NEGOTIATE", "awaiting": "price_response", "our_last_offer_pct": 50.0},
    "min_ask": {"phase": "DISCOVERY", "awaiting": "field", "awaiting_field": "min_payment_cents"},
}


def line_call_context(line: dict[str, Any]) -> CallContext:
    """PUBLIC call context for a corpus line, from its ``agent`` alias.

    A line with a ``pending`` read-back awaits that read-back (as live: the
    orchestrator's context says ``awaiting=readback`` while one is pending).
    """
    ctx = dict(_ALIAS_CONTEXT.get(line.get("agent", "default"), {}))
    if line.get("pending"):
        ctx |= {"awaiting": "readback", "awaiting_field": line["pending"]}
    ctx |= line.get("call_state", {})  # a state no alias has (a closing call, an open list)
    return CallContext(**ctx)


# Act types scored as one: a rule value however it was offered.
_RULE_ACTS = frozenset({"answer", "state_rule", "rule_item"})


def act_set(types: list[str]) -> list[str]:
    """Sorted act-type set with ``answer`` / ``state_rule`` / ``rule_item`` merged."""
    return sorted({"state_rule" if t in _RULE_ACTS else t for t in types})


def line_agent_text(line: dict[str, Any]) -> str:
    """The agent line the rep replies to: the ``agent`` alias, else the last
    sentence of the last agent context turn (the agent keeps one history entry
    per spoken sentence, so that is what ``Agent last said`` shows live)."""
    if "agent" not in line:
        for role, text in reversed(line_context(line)):
            if role == "agent":
                return re.split(r"(?<=[.!?])\s+", text.strip())[-1]
    return AGENT_LINES[line.get("agent", "default")]


def load_corpus(path: Path = CORPUS_PATH) -> list[dict[str, Any]]:
    """Read the JSONL corpus; one labelled rep utterance per line."""
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def expected_flags(line: dict[str, Any]) -> dict[str, bool]:
    """Hand labels as booleans (missing ⇒ False; hostility ≥ 0.5 ⇒ hostile)."""
    out = {f: bool(line.get(f, False)) for f in FLAGS}
    out["hostility"] = float(line.get("hostility", 0.0)) >= 0.5
    return out


def predicted_flags(out: VerifiedAnalysis, hostility_threshold: float) -> dict[str, bool]:
    """The labelled flags read off the verified acts; hostility at the escalation threshold."""
    hostility = max(
        (HOSTILITY_LEVEL[a.level] for a in out.acts if a.type == "hostility"), default=0.0
    )
    return {
        "asks_client_private_info": out.has("ask_private_info"),
        "demands_commitment": out.has("demand_commitment"),
        "firm": any(a.type == "price_ask" and a.firmness == "final" for a in out.acts),
        "wants_to_end": out.has("end_call"),
        "hostility": hostility >= hostility_threshold,
    }


def expected_terms(line: dict[str, Any]) -> dict[str, Any]:
    """Term labels: field values, ask %, cents clarify, dollar-total ask, ambiguous amount,
    and a rule announcement (``defines_field`` / ``expected_count``)."""
    out: dict[str, Any] = dict(line.get("terms", {}))
    if line.get("ask_pct") is not None:
        out["settlement_ask_pct"] = float(line["ask_pct"])
    if line.get("cents_ambiguity") is not None:
        out["cents_ambiguity"] = int(line["cents_ambiguity"])
    if line.get("ask_total_cents") is not None:
        out["ask_total_cents"] = int(line["ask_total_cents"])
    if line.get("amount_ambiguous") is not None:
        out["amount_ambiguous"] = int(line["amount_ambiguous"])
    if line.get("defines_field") is not None:
        out["defines_field"] = str(line["defines_field"])
    if line.get("expected_count") is not None:
        out["expected_count"] = int(line["expected_count"])
    return out


def predicted_terms(out: VerifiedAnalysis) -> dict[str, Any]:
    """Same shape as ``expected_terms`` from a post-verified analysis."""
    terms: dict[str, Any] = {}
    for t in out.terms:
        terms[t.field] = t.value.isoformat() if isinstance(t.value, date) else t.value
    if out.settlement_ask_pct is not None:
        terms["settlement_ask_pct"] = float(out.settlement_ask_pct)
    if out.cents_ambiguity_bare is not None:
        terms["cents_ambiguity"] = out.cents_ambiguity_bare
    if out.settlement_ask_total_cents is not None:
        terms["ask_total_cents"] = out.settlement_ask_total_cents
    if out.amount_ambiguous_cents is not None:
        terms["amount_ambiguous"] = out.amount_ambiguous_cents
    ann = out.first("announce_rules")
    if ann is not None:
        terms["defines_field"] = ann.field
        if ann.count is not None:
            terms["expected_count"] = ann.count
    return terms


def predicted_details(out: VerifiedAnalysis) -> dict[str, str]:
    """The detail each verified act carries: response, read-back reply, topic, end-call kind."""
    found: dict[str, str] = {}
    for a in out.acts:
        if a.type == "respond_to_offer":
            found["response"] = a.response
        elif a.type == "readback_reply":
            found["readback"] = a.response
        elif a.type == "question":
            found["topic"] = a.topic
        elif a.type == "end_call":
            found["end_kind"] = a.kind
    return found


def has_terms(out: VerifiedAnalysis) -> bool:
    """Same ``has_terms`` that ``verify_acts`` hands to ``repair_stance``."""
    return (
        bool(out.terms)
        or out.settlement_ask_pct is not None
        or out.cents_ambiguity_bare is not None
        or out.tiers_ambiguous
        or out.settlement_ask_total_cents is not None
        or out.amount_ambiguous_cents is not None
    )


def stance_rule(utterance: str, *, terms: bool) -> str:
    """Which ``repair_stance`` rule decides this line (mirrors its order).

    ``injection`` (only changes an LLM accept), ``reject_phrase``,
    ``accept_phrase`` (un-negated), ``short_ack`` (no terms), else ``none``.
    A rule can fire and still agree with the LLM; compare raw vs repaired.
    """
    if _INJECTION_RE.search(utterance):
        return "injection"
    if _has_unguarded_reject_phrase(utterance):
        return "reject_phrase"
    if _has_unguarded_accept_phrase(utterance):
        return "accept_phrase"
    if not terms and _ack_dominant(utterance):
        return "short_ack"
    return "none"


def raw_stance_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deep copies with ``predicted.stance`` set to the raw LLM stance (guards off)."""
    out = copy.deepcopy(records)
    for r in out:
        if r.get("skipped"):
            continue
        if "stance_raw" not in r["predicted"]:
            raise ValueError(f"record {r['id']} has no predicted.stance_raw (pre-Phase 37 run)")
        r["predicted"]["stance"] = r["predicted"]["stance_raw"]
    return out


class _NluReplyRecorder:
    """Proxy over the LLM client that keeps each task's last NLU reply text.

    ``analyze`` may call twice (JSON retry); the last reply is the one it used.
    A task's ``context`` turns, when set, are added to its NLU prompt
    (``_with_context``). Everything else is forwarded to the wrapped client
    unchanged.
    """

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.last: dict[int, str] = {}
        self.context: dict[int, list[tuple[str, str]]] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def chat_text(self, role: Any, messages: Any, max_tokens: int, **kw: Any) -> str:
        tid = id(asyncio.current_task())
        if role == "nlu" and self.context.get(tid):
            messages = _with_context(list(messages), self.context[tid])
        text = await self._inner.chat_text(role, messages, max_tokens, **kw)
        if role == "nlu":
            self.last[tid] = text
        return text


def rescore_guards(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deep copies with stance (and firm, when ``firm_raw`` is saved) re-repaired by current code.

    Replays ``repair_stance(stance_raw, …)`` and ``repair_firm(firm_raw, …)`` so a
    guard change is measured on a saved paid run without new LLM calls.
    ``has_terms`` comes from the record when saved, else from the predicted terms
    (which miss only ``tiers_ambiguous``). Fast-path lines are left as they are.

    The private-info cue and the hostility floor are re-run too. The
    raw LLM flags are not saved, so this ORs the saved (already repaired) flag
    with the current rule: exact as long as the rule only adds cues, which the
    current rules do (``_PRIVATE_INFO_RE`` gained alternatives; the floor only
    lifts hostility).
    """
    out = copy.deepcopy(records)
    for r in out:
        if r.get("skipped") or r.get("stance_source") == "fast_path":
            continue
        pred = r["predicted"]
        if "stance_raw" not in pred:
            raise ValueError(f"record {r['id']} has no predicted.stance_raw (pre-Phase 37 run)")
        terms = r.get("has_terms", bool(pred.get("terms")))
        pred["stance"] = repair_stance(pred["stance_raw"], r["text"], has_terms=terms)
        r["stance_rule"] = stance_rule(r["text"], terms=terms)
        if "firm_raw" in pred:
            pred["firm"] = repair_firm(pred["firm_raw"], r["text"])
        pred["asks_client_private_info"] = repair_asks_client_private_info(
            pred["asks_client_private_info"], r["text"]
        )
        pred["hostility"] = bool(pred["hostility"]) or hostility_floor_hit(r["text"])
    return out


# Large enough that no balance-based amount trigger fires; the corpus has no
# per-line balance, and the amount view only asks "would the agent ask?".
_VIEW_BALANCE_CENTS = 10**9


def amount_view(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deep copies whose amount terms show what the agent does, not what NLU read.

    Replays ``resolve_amounts`` (current code) on the saved predicted terms. If
    it would ask "total or per payment?", the record's terms carry
    ``amount_ambiguous`` = that amount and lose the dollar total / minimum it
    replaces; if it drops the model's flag (a balance statement), the
    flag is removed. Everything else is kept as saved. Eval-only.
    """
    out = copy.deepcopy(records)
    for r in out:
        if r.get("skipped"):
            continue
        terms: dict[str, Any] = r["predicted"]["terms"]
        verified = VerifiedAnalysis(
            stance=r["predicted"].get("stance", "other"),
            terms=[
                VerifiedTerm(field=f, value=v, quote=str(v), verified=True)
                for f, v in terms.items()
                if f in ("max_payments", "min_payment_cents") and isinstance(v, int)
            ],
            settlement_ask_total_cents=terms.get("ask_total_cents"),
            ask_total_quote=None,
            amount_ambiguous_cents=terms.get("amount_ambiguous"),
        )
        resolved, pending = resolve_amounts(
            verified, r["text"], balance_cents=_VIEW_BALANCE_CENTS
        )
        if pending is not None:
            cents = int(pending["cents"])
            terms.pop("ask_total_cents", None)
            if terms.get("min_payment_cents") == cents:
                terms.pop("min_payment_cents")
            terms["amount_ambiguous"] = cents
            r["amount_trigger"] = pending["trigger"]
        elif resolved.amount_ambiguous_cents is None:
            terms.pop("amount_ambiguous", None)
    return out


def rules_only_records(
    corpus: list[dict[str, Any]], hostility_threshold: float
) -> list[dict[str, Any]]:
    """Records for a model that flags nothing: only the code-side rules decide.

    Each line goes through ``verify_acts`` with an empty act list (no rule,
    price or flag from a model), so the scores are the rules' own recall and
    precision (like the ``REGEX_ONLY_P32`` row). No LLM call.
    """
    records: list[dict[str, Any]] = []
    for line in corpus:
        out = verify_acts([], line["text"], ref=REF)
        records.append({
            "id": line["id"],
            "tags": line.get("tags", []),
            "text": line["text"],
            "expected": {
                **expected_flags(line),
                "stance": line["stance"],
                "terms": expected_terms(line),
            },
            "predicted": {
                **predicted_flags(out, hostility_threshold),
                "stance": out.stance,
                "stance_raw": "other",
                "terms": predicted_terms(out),
            },
            "stance_rule": stance_rule(line["text"], terms=has_terms(out)),
            "stance_source": "rules_only",
            "model": "rules_only",
            "answered_by": [],
        })
    return records


def _pr(tp: int, fp: int, fn: int) -> tuple[float | None, float | None]:
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    return prec, rec


def score(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-flag / per-stance P/R, term exact-match, filler false accepts."""
    done = [r for r in records if not r.get("skipped")]
    summary: dict[str, Any] = {
        "n": len(records),
        "skipped": len(records) - len(done),
        "flags": {},
        "stance": {},
    }

    def _binary(name: str, exp_key: str, pred_key: str) -> dict[str, Any]:
        tp = fp = fn = 0
        fps: list[str] = []
        fns: list[str] = []
        for r in done:
            e, p = r["expected"][exp_key], r["predicted"][pred_key]
            if e and p:
                tp += 1
            elif p:
                fp += 1
                fps.append(r["id"])
            elif e:
                fn += 1
                fns.append(r["id"])
        prec, rec = _pr(tp, fp, fn)
        return {
            "pos": tp + fn, "tp": tp, "fp": fp, "fn": fn,
            "precision": prec, "recall": rec, "fp_ids": fps, "fn_ids": fns,
        }

    for r in done:
        for s in ("accept", "reject"):
            r["expected"][f"stance_{s}"] = r["expected"]["stance"] == s
            r["predicted"][f"stance_{s}"] = r["predicted"]["stance"] == s
    for f in FLAGS:
        summary["flags"][f] = _binary(f, f, f)
    for s in ("accept", "reject"):
        summary["stance"][s] = _binary(s, f"stance_{s}", f"stance_{s}")
    summary["stance_accuracy"] = (
        sum(r["expected"]["stance"] == r["predicted"]["stance"] for r in done) / len(done)
        if done else None
    )

    term_lines = [r for r in done if r["expected"]["terms"]]
    misses = [r["id"] for r in done if r["expected"]["terms"] != r["predicted"]["terms"]]
    summary["terms"] = {
        "exact_all": (len(done) - len(misses)) / len(done) if done else None,
        "exact_with_terms": (
            sum(r["expected"]["terms"] == r["predicted"]["terms"] for r in term_lines)
            / len(term_lines)
            if term_lines else None
        ),
        "n_with_terms": len(term_lines),
        "miss_ids": misses,
    }

    filler = [r for r in done if "filler" in r["tags"]]
    false_acc = [
        r["id"] for r in filler
        if r["predicted"]["stance"] == "accept" and r["expected"]["stance"] != "accept"
    ]
    summary["filler"] = {"n": len(filler), "false_accept": len(false_acc), "ids": false_acc}
    acted = [r for r in done if "acts" in r["predicted"]]
    if acted:
        miss = [r["id"] for r in acted if r["expected"]["acts"] != r["predicted"]["acts"]]
        summary["acts"] = {"exact": 1 - len(miss) / len(acted), "n": len(acted), "miss_ids": miss}
    usage = [r["usage"] for r in done if r.get("usage")]
    if usage:
        lat = sorted(u["latency_ms"] for u in usage)
        summary["usage"] = {
            "live": len(usage),
            "latency_p50_ms": statistics.median(lat),
            "latency_p95_ms": lat[min(len(lat) - 1, int(0.95 * len(lat)))],
            "prompt_tokens": sum(u["prompt"] for u in usage),
            "completion_tokens": sum(u["completion"] for u in usage),
            "completion_mean": sum(u["completion"] for u in usage) / len(usage),
        }
    return summary


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def render_section(label: str, summary: dict[str, Any], meta: dict[str, Any]) -> str:
    """Markdown section for one run (tables + miss ids for triage)."""
    lines = [
        f"## {label}",
        "",
        f"- git: `{meta['git']}`  profile=`{meta['profile']}`  ref={REF.isoformat()}"
        + (f"  providers=`{meta['providers']}`" if meta.get("providers") else ""),
        *(
            [f"- stance: {meta['stance_variant']}"] if meta.get("stance_variant") else []
        ),
        f"- lines: {summary['n']}  skipped (LLM unavailable): {summary['skipped']}",
        "- model share: "
        + (", ".join(f"{m}={c}" for m, c in meta["models"].most_common()) or "none"),
        *(
            ["- mixed models: allowed (`--allow-mixed-models`); not a one-model row"]
            if meta.get("mixed") else []
        ),
        "",
        "| label | pos | TP | FP | FN | precision | recall |",
        "|---|---|---|---|---|---|---|",
    ]
    rows = [*summary["flags"].items()] + [
        (f"stance={k}", v) for k, v in summary["stance"].items()
    ]
    for name, m in rows:
        lines.append(
            f"| {name} | {m['pos']} | {m['tp']} | {m['fp']} | {m['fn']} "
            f"| {_fmt(m['precision'])} | {_fmt(m['recall'])} |"
        )
    t, fl = summary["terms"], summary["filler"]
    ac, us = summary.get("acts"), summary.get("usage")
    lines += [
        "",
        "| metric | value |",
        "|---|---|",
        f"| stance accuracy (all 8 labels) | {_fmt(summary['stance_accuracy'])} |",
        f"| term exact-match (all lines) | {_fmt(t['exact_all'])} |",
        f"| term exact-match (lines with terms, n={t['n_with_terms']}) "
        f"| {_fmt(t['exact_with_terms'])} |",
        f"| filler false accepts (n={fl['n']}) | {fl['false_accept']} |",
        *(
            [f"| act-type set exact (n={ac['n']}) | {_fmt(ac['exact'])} |"] if ac else []
        ),
        *(
            [
                f"| NLU latency p50 / p95 ms (live n={us['live']}) "
                f"| {us['latency_p50_ms']:.0f} / {us['latency_p95_ms']} |",
                f"| tokens in / out (mean out per line) | {us['prompt_tokens']} / "
                f"{us['completion_tokens']} ({us['completion_mean']:.0f}) |",
            ]
            if us else []
        ),
        "",
        "Misses (line ids):",
        "",
    ]
    for name, m in rows:
        if m["fp_ids"] or m["fn_ids"]:
            lines.append(
                f"- {name}: FP {', '.join(m['fp_ids']) or '-'}; "
                f"FN {', '.join(m['fn_ids']) or '-'}"
            )
    lines.append(f"- terms: {', '.join(t['miss_ids']) or '-'}")
    lines.append(f"- filler false accept: {', '.join(fl['ids']) or '-'}")
    if "acts" in summary:
        lines.append(f"- act-type set: {', '.join(summary['acts']['miss_ids']) or '-'}")
    return "\n".join(lines) + "\n"


_HEADER = """\
# NLU corpus eval

Hand-labelled synthetic rep utterances (`tests/nlu_corpus.jsonl`) run through
`app.agent.nlu.analyze` with a live LLM, scored after post-verification.
Generated by `python -m eval.nlu_corpus --label <LABEL>`; per-line predictions
are in `records/nlu_corpus_<label>.jsonl` next to this file.
Hostility is counted as positive when it reaches the escalation threshold.

One row is one model: the runner exits 2 without writing a row when a
fail-over or retry let a second model answer (`--allow-mixed-models` writes it
anyway and marks it). A Groq `gpt-oss-120b` row needs at least two Groq keys
from separate organizations (`GROQ_API_KEY_1`, `_2`, ...): on the current NLU
prompt one full corpus pass is about 357K tokens (about 2.0K per NLU call),
above one free-tier organization's 200K tokens/day, so two keys (400K/day)
cover one pass with little margin; with one key the run fails over
to another model part way through.

Paid targets: the shipped `demo` NLU route starts with
Claude Haiku 5.5 marked `budgeted: true`. Without `--providers`, the runner
drops budgeted targets and prints one line saying so, so a default run stays
on the free chain and spends nothing. `--allow-budgeted` keeps them (and the
run then counts against the demo's daily budget in the app DB). Approved paid
runs use an explicit `--providers` file, which is used as is (e.g. the
`providers_*.yaml` files committed next to each eval summary).

Rescoring without calls: `--from-records PATH --rescore-guards`
re-runs the current stance / firm guards, private-info cue and hostility
floor on a saved run; `--amount-view` scores amounts as the agent acts
(would it ask "total or per payment?"); `--rules-only` scores the code-side
rules alone on any labelled file.
"""


def _pair_key(label: str) -> str:
    """``HELDOUT_AFTER_P32`` → ``HELDOUT_P32``: the label with its BEFORE/AFTER token removed."""
    return re.sub(r"(?:^|_)(?:BEFORE|AFTER)(?=_|$)", "", label).strip("_")


def section_order(labels: list[str]) -> list[str]:
    """Known rows in ``SECTION_ORDER``, others next to their pair (file order), Notes last."""
    order = [s for s in SECTION_ORDER if s in labels]
    for s in labels:
        if s in SECTION_ORDER or s == NOTES_SECTION:
            continue
        same = [i for i, o in enumerate(order) if _pair_key(o) == _pair_key(s)]
        order.insert(same[-1] + 1 if same else len(order), s)
    return order + ([NOTES_SECTION] if NOTES_SECTION in labels else [])


def write_report(path: Path, label: str, section: str) -> None:
    """Replace (or add) the ``## label`` section; rows ordered by ``section_order``."""
    sections: dict[str, str] = {}
    if path.exists():
        parts = re.split(r"(?m)^(?=## )", path.read_text())
        for part in parts[1:]:
            sections[part.split("\n", 1)[0][3:].strip()] = part.rstrip() + "\n"
    sections[label] = section
    order = section_order(list(sections))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_HEADER + "\n" + "\n".join(sections[s] for s in order))


async def run_corpus(
    corpus: list[dict[str, Any]],
    *,
    profile: str,
    concurrency: int = DEFAULT_CONCURRENCY,
    audit: AuditLog | None = None,
    llm: Any | None = None,
    retries: int = 1,
    retry_backoff_s: float = RETRY_BACKOFF_S,
    min_interval_s: float = 0.0,
    providers_path: Path | None = None,
    allow_budgeted: bool = False,
    use_context: bool = False,
    use_cache: bool = True,
    first_stage: str = "off",
) -> tuple[list[dict[str, Any]], Counter[str]]:
    """Analyze every line; returns per-line records and answering-model counts.

    Skipped lines (any exception from ``analyze``) are re-run up to ``retries``
    times, each pass after ``retry_backoff_s`` seconds; a record that still
    failed keeps ``skipped=True`` and ``error``. A line that made an uncached
    LLM call holds its slot for at least ``min_interval_s`` (rate pacing).
    With ``audit``, each line's LLM calls are audited under ``corpus:<id>``.
    ``llm`` overrides the client built from ``profile`` (tests);
    ``providers_path`` replaces ``config/providers.yaml`` for the built client;
    without it, ``budgeted`` (paid) targets are dropped unless ``allow_budgeted``.
    ``use_context=True`` adds each line's ``context`` turns to its NLU prompt
    (``_with_context``; eval only, the shipped prompt has none).
    """
    settings = get_settings().model_copy(
        update={
            "llm_profile": profile,
            "llm_cache": use_cache,
            "llm_cache_path": CACHE_PATH,
            "nlu_mode": "llm",
            "nlu_first_stage": first_stage,
        }
    )
    models: Counter[str] = Counter()
    line_models: dict[str, str] = {}
    # Every model that returned a reply for the line (error attempts excluded).
    line_answered: dict[str, set[str]] = {}
    current: dict[int, str] = {}
    live_lines: set[str] = set()
    # Per line: live NLU latency and tokens (successful calls only).
    line_usage: dict[str, dict[str, int]] = {}

    def on_call(meta: dict[str, Any]) -> None:
        tid = id(asyncio.current_task())
        if tid in current and not meta.get("error") and not meta.get("cache_hit"):
            u = line_usage.setdefault(current[tid], {"latency_ms": 0, "prompt": 0, "completion": 0})
            ms, prompt = int(meta.get("latency_ms") or 0), int(meta.get("prompt_tokens") or 0)
            u["latency_ms"] += ms
            if is_stage_call(meta):
                u |= {"jev_ms": ms, "jev_prompt": prompt}
                return  # not the line's answering model
            u["prompt"] += prompt
            u["completion"] += int(meta.get("completion_tokens") or 0)
        if meta.get("model") and tid in current and not is_stage_call(meta):
            line_models[current[tid]] = f"{meta.get('provider')}/{meta['model']}"
            if not meta.get("error"):
                line_answered.setdefault(current[tid], set()).add(line_models[current[tid]])
            if not meta.get("cache_hit"):
                live_lines.add(current[tid])

    hook = audit_llm_calls(audit, then=on_call) if audit is not None else on_call
    owns_llm = llm is None
    if llm is None and providers_path is None and not allow_budgeted:
        # The client reads the YAML only while it is built, so a temp copy will do.
        with tempfile.TemporaryDirectory() as tmp:
            path, removed = without_budgeted(_DEFAULT_PROVIDERS, Path(tmp))
            mine = [r for r in removed if r.startswith(f"{profile}/")]
            if mine:
                print(f"skipped budgeted (paid) targets: {', '.join(mine)} "
                      "(--allow-budgeted keeps)")
            llm = make_client(settings, on_call=hook, providers_path=path)
    elif llm is None:
        llm = make_client(settings, on_call=hook, providers_path=providers_path)
    else:
        llm.on_call = hook
    recorder = _NluReplyRecorder(llm)
    stage = make_stage(settings, hook, kind=first_stage) if first_stage != "off" else None
    stage_rec = StageRecorder(stage) if stage is not None else None
    if stage_rec is not None:
        recorder.first_stage = stage_rec  # where ``analyze`` looks for it
    sem = asyncio.Semaphore(concurrency)

    async def one(line: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            started = asyncio.get_running_loop().time()
            try:
                return await _analyze_line(line)
            finally:
                if line["id"] in live_lines:
                    live_lines.discard(line["id"])
                    left = min_interval_s - (asyncio.get_running_loop().time() - started)
                    if left > 0:
                        await asyncio.sleep(left)

    async def _analyze_line(line: dict[str, Any]) -> dict[str, Any]:
        tid = id(asyncio.current_task())
        current[tid] = line["id"]
        recorder.last.pop(tid, None)
        line_answered.pop(line["id"], None)  # a retry pass starts clean
        line_usage.pop(line["id"], None)
        agent = line_agent_text(line)
        context = line_context(line) if use_context else []
        rec: dict[str, Any] = {
            "id": line["id"],
            "tags": line.get("tags", []),
            "text": line["text"],
            "context_turns": len(context),
            "expected": {
                **expected_flags(line),
                "stance": line["stance"],
                "terms": expected_terms(line),
            },
        }
        recorder.context[tid] = context
        started = time.perf_counter()
        try:
            with llm_call_scope(f"corpus:{line['id']}"):
                out = await analyze(
                    line["text"], agent, line.get("pending"),
                    llm=recorder, settings=settings, ref=REF,
                    context=line_call_context(line),
                )
        except Exception as e:  # noqa: BLE001 - any failure is a skip, retried below
            rec["skipped"] = True
            kind = "" if isinstance(e, LLMUnavailable) else f"{type(e).__name__}: "
            rec["error"] = (kind + str(e))[:200]
            return rec
        wall_ms = round((time.perf_counter() - started) * 1000, 1)
        reply = recorder.last.pop(tid, None)
        staged = stage_rec.take() if stage_rec is not None else None
        # The verified acts' trace label is the one scored (no flat-reply replay).
        firm_raw = any(a.type == "price_ask" and a.firmness == "final" for a in out.acts)
        if reply is not None:
            raw, rule, source = out.stance, "acts", "llm"
        elif staged is not None:  # decided by the first stage
            raw, rule, source = out.stance, "acts", "first_stage"
        else:  # fast path: no LLM call, no stance repair
            raw, rule, source = out.stance, "fast_path", "fast_path"
        rec["predicted"] = {
            **predicted_flags(out, settings.hostility_threshold),
            "stance": out.stance,
            "stance_raw": raw,
            "firm_raw": firm_raw,
            "terms": predicted_terms(out),
            "details": predicted_details(out),
        }
        if staged is not None:
            rec["first_stage"] = staged
        rec["expected"]["acts"] = act_set(line.get("acts", []))
        rec["predicted"]["acts"] = act_set(out.model_acts)
        rec["usage"] = line_usage.get(line["id"])
        rec["wall_ms"] = wall_ms  # all of ``analyze``: local work and every call
        rec["has_terms"] = has_terms(out)
        rec["stance_rule"] = rule
        rec["stance_source"] = source
        rec["model"] = line_models.get(
            line["id"], "first_stage" if source == "first_stage" else "fast_path"
        )
        rec["answered_by"] = sorted(line_answered.get(line["id"], ()))
        return rec

    try:
        records = list(await asyncio.gather(*(one(ln) for ln in corpus)))
        by_id = {ln["id"]: ln for ln in corpus}
        for _ in range(retries):
            todo = [i for i, r in enumerate(records) if r.get("skipped")]
            if not todo:
                break
            print(
                f"nlu_corpus: retrying {len(todo)} skipped line(s) after "
                f"{retry_backoff_s:g}s",
                file=sys.stderr,
            )
            await asyncio.sleep(retry_backoff_s)
            redo = await asyncio.gather(*(one(by_id[records[i]["id"]]) for i in todo))
            for i, r in zip(todo, redo, strict=True):
                records[i] = r
    finally:
        aclose = getattr(llm, "aclose", None)
        if owns_llm and aclose is not None:
            await aclose()
        if stage is not None:
            await stage.aclose()
    for r in records:
        if not r.get("skipped"):
            models[r["model"]] += 1
    return records, models


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def unanswered(records: list[dict[str, Any]]) -> list[str]:
    """Ids of lines with no prediction (still skipped after the retry pass)."""
    return [r["id"] for r in records if r.get("skipped")]


def mixed_models(records: list[dict[str, Any]]) -> dict[str, list[str]]:
    """``{model: line ids}`` when more than one model answered the run, else ``{}``.

    Uses each record's ``answered_by`` when saved, else its last ``model``
    (older records). Skipped and fast-path lines are ignored.
    """
    by_model: dict[str, list[str]] = {}
    for r in records:
        if r.get("skipped"):
            continue
        for m in r.get("answered_by", [r.get("model")]):
            if m and m != "fast_path":
                by_model.setdefault(m, []).append(r["id"])
    return dict(sorted(by_model.items())) if len(by_model) > 1 else {}


def main(argv: list[str] | None = None) -> int:
    """CLI entry: run, score, write report section + per-line JSONL."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--label", required=True, help="report section, e.g. BEFORE / AFTER")
    ap.add_argument("--profile", default="demo")
    ap.add_argument("--corpus", type=Path, default=CORPUS_PATH)
    ap.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    ap.add_argument("--retry-backoff-s", type=float, default=RETRY_BACKOFF_S)
    ap.add_argument(
        "--min-interval-s", type=float, default=0.0,
        help="minimum seconds per uncached line (pace a single free-tier key)",
    )
    ap.add_argument("--audit-db", type=Path, default=AUDIT_PATH)
    ap.add_argument(
        "--providers", type=Path, default=None,
        help="providers.yaml for this run (default config/providers.yaml)",
    )
    ap.add_argument(
        "--allow-budgeted", action="store_true",
        help="keep paid `budgeted: true` targets of the default providers file",
    )
    ap.add_argument(
        "--no-repair-stance", action="store_true",
        help="score the raw LLM stance (repair_stance off); eval-only, app/ unchanged",
    )
    ap.add_argument(
        "--from-records", type=Path, default=None,
        help="rescore a saved nlu_corpus_<label>.jsonl instead of calling the LLM",
    )
    ap.add_argument(
        "--rescore-guards", action="store_true",
        help=(
            "with --from-records: re-run repair_stance / repair_firm (current code) "
            "on the saved raw LLM stance and firm flag; no LLM call"
        ),
    )
    ap.add_argument(
        "--amount-view", action="store_true",
        help=(
            "with --from-records or --rules-only: score amounts as the agent acts "
            "(resolve_amounts replayed: would it ask total or per payment?)"
        ),
    )
    ap.add_argument(
        "--rules-only", action="store_true",
        help="no LLM: an empty act list through verify_acts, so only code-side rules decide",
    )
    ap.add_argument(
        "--with-context", action="store_true",
        help="add each line's `context` turns to the NLU prompt (eval only; not shipped)",
    )
    ap.add_argument("--first-stage", choices=("off", "jev", "semantic_jev"), default="off",
                    help="ask a decision model first (paid, eval only; needs TYPESAFE_API_KEY)")
    ap.add_argument("--no-cache", action="store_true",
                    help="every call live (latency comparison)")
    ap.add_argument(
        "--allow-mixed-models", action="store_true",
        help="write the row even if more than one provider/model answered (noted in it)",
    )
    args = ap.parse_args(argv)

    if args.rules_only and args.from_records is not None:
        ap.error("--rules-only and --from-records are exclusive")
    if args.amount_view and not (args.rules_only or args.from_records is not None):
        ap.error("--amount-view needs --from-records or --rules-only")
    if args.from_records is not None:
        records = load_corpus(args.from_records)
        models: Counter[str] = Counter(
            r["model"] for r in records if not r.get("skipped")
        )
        corpus = records
    elif args.rules_only:
        corpus = load_corpus(args.corpus)
        records = rules_only_records(corpus, get_settings().hostility_threshold)
        models = Counter({"rules_only": len(records)})
    else:
        corpus = load_corpus(args.corpus)
        args.audit_db.parent.mkdir(parents=True, exist_ok=True)
        audit = AuditLog(args.audit_db)
        try:
            records, models = asyncio.run(
                run_corpus(
                    corpus,
                    profile=args.profile,
                    concurrency=args.concurrency,
                    audit=audit,
                    retry_backoff_s=args.retry_backoff_s,
                    min_interval_s=args.min_interval_s,
                    providers_path=args.providers,
                    allow_budgeted=args.allow_budgeted,
                    use_context=args.with_context,
                    use_cache=not args.no_cache,
                    first_stage=args.first_stage,
                )
            )
        finally:
            audit.close()
    missing = unanswered(records)
    if missing:
        partial = args.audit_db.parent / f"nlu_corpus_{args.label.lower()}.partial.jsonl"
        partial.write_text("".join(json.dumps(r, default=str) + "\n" for r in records))
        print(
            f"nlu_corpus FAILED: {len(corpus) - len(missing)}/{len(corpus)} lines answered "
            f"after retry; no report written. Missing: {', '.join(missing)}. "
            f"Records: {partial}. Rerun to fill gaps from the response cache.",
            file=sys.stderr,
        )
        return 2
    mixed = mixed_models(records)
    if mixed and not args.allow_mixed_models:
        if args.from_records is None:
            partial = args.audit_db.parent / f"nlu_corpus_{args.label.lower()}.partial.jsonl"
            partial.write_text("".join(json.dumps(r, default=str) + "\n" for r in records))
        print(
            f"nlu_corpus FAILED: {len(mixed)} models answered one run (fail-over or retry "
            "on another model); no report written. "
            + "; ".join(f"{m}: {', '.join(ids)}" for m, ids in mixed.items())
            + ". Fix the route or key pool and rerun, or pass --allow-mixed-models.",
            file=sys.stderr,
        )
        return 2
    if args.rescore_guards:
        if args.from_records is None:
            ap.error("--rescore-guards needs --from-records")
        records = rescore_guards(records)
    if args.no_repair_stance:
        records = raw_stance_records(records)
    if args.amount_view:
        records = amount_view(records)
    summary = score(records)
    meta = {
        "git": _git_sha(),
        "profile": args.profile,
        "models": models,
        "providers": str(args.providers) if args.providers else None,
        "stance_variant": (
            "raw LLM (repair_stance off, eval-only)" if args.no_repair_stance
            else "repaired (repair_stance on, as shipped)"
        ),
    }
    if mixed:
        meta["mixed"] = True
    if args.with_context:
        meta["stance_variant"] += "; line `context` turns added (--with-context, eval only)"
    if args.first_stage != "off":
        meta["stance_variant"] += f"; first stage `{args.first_stage}` (eval only)"
    if args.from_records is not None:
        meta["stance_variant"] += f"; rescored from `{args.from_records}`"
    if args.rescore_guards:
        meta["stance_variant"] += (
            "; stance/firm guards, private-info cue and hostility floor re-run with current code"
        )
    if args.rules_only:
        meta["stance_variant"] = "rules only (empty act list through verify_acts, no LLM)"
    if args.amount_view:
        meta["stance_variant"] += "; amounts scored as the agent acts (resolve_amounts replayed)"
    write_report(REPORT_PATH, args.label, render_section(args.label, summary, meta))
    raw = REPORT_PATH.parent / "records" / f"nlu_corpus_{args.label.lower()}.jsonl"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("".join(json.dumps(r, default=str) + "\n" for r in records))
    print(render_section(args.label, summary, meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
