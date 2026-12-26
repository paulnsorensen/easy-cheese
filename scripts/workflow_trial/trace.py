"""Validate the streaming harness record before each resume and at settlement."""

import json
import math
from decimal import Decimal
from pathlib import Path
from typing import cast

from compare_workflows import Plan, Row, count, label, mapping
from workflow_trial.cases import MAX_CENTS, MAX_TOKENS


def measurements(trace: Path, session: str, plan: Plan, status: str) -> Row:
    versions: set[str] = set()
    contexts: dict[str, str] = {}
    usage: set[str] = set()
    dollars = Decimal(0)
    tokens = 0
    for line in (trace / "events.jsonl").read_bytes().split(b"\n"):
        if not line.strip():
            continue
        event = mapping(cast(object, json.loads(line)))
        if event.get("type") == "system" and event.get("subtype") == "init":
            versions.add("claude-code@" + label(event.get("claude_code_version")))
        elif event.get("type") == "assistant":
            parent = event.get("parent_tool_use_id")
            context = "root" if parent is None else label(parent)
            model = label(mapping(event.get("message")).get("model"))
            if contexts.setdefault(context, model) != model:
                raise ValueError("model changed in one context")
        elif event.get("type") == "result":
            if event.get("session_id") != session or event.get("permission_denials") != []:
                raise ValueError("stop: session mismatch or unverified permissions")
            cost = event.get("total_cost_usd")
            if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not math.isfinite(cost) or cost < 0:
                raise ValueError("invalid cost")
            dollars += Decimal(str(cost))
            for model, value in mapping(event.get("modelUsage")).items():
                usage.add(label(model))
                tokens += sum(count(mapping(value), k) for k in (
                    "inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens",
                ))
    # Interrupted sessions can lack a final usage event. The host must settle them.
    models = set(contexts.values())
    if versions != {plan.harness}:
        raise ValueError("stop: harness mismatch")
    if contexts.get("root") != plan.bindings["cheese"][0] or not models <= {v[0] for v in plan.bindings.values()}:
        raise ValueError("stop: missing router or unexpected model")
    if not usage <= models:
        raise ValueError("missing execution metadata or unaccounted model usage")
    if status in ("complete", "resume") and (models != usage or not tokens):
        raise ValueError("missing execution metadata or unaccounted model usage")
    if tokens > MAX_TOKENS or dollars * 100 > MAX_CENTS:
        raise ValueError("stop: exceeded reservation")
    if status == "resume" and (tokens == MAX_TOKENS or dollars * 100 == MAX_CENTS):
        raise ValueError("stop: exhausted reservation")
    return {"harness": versions.pop(), "models": contexts, "tokens": tokens, "cents": math.ceil(dollars * 100)}
