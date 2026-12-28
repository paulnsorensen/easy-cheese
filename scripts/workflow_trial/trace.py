"""Validate the streaming harness record before each resume and at settlement."""

import json
import math
from collections.abc import Iterator
from contextlib import suppress
from decimal import Decimal
from pathlib import Path
from typing import cast

from compare_workflows import Plan, Row, count, label, mapping
from workflow_trial.cases import MAX_CENTS, MAX_TOKENS
from workflow_trial.limits import bounded_lines


def turn_usage(event: Row, models: set[str]) -> tuple[int, Decimal]:
    cost = event.get("total_cost_usd")
    if isinstance(cost, bool) or not isinstance(cost, (int, float)) or cost < 0:
        raise ValueError("invalid cost")
    try:
        finite = math.isfinite(cost)
    except OverflowError as error:
        raise ValueError("invalid cost") from error
    if not finite:
        raise ValueError("invalid cost")
    usage = mapping(event.get("modelUsage"))
    if not usage.keys() <= models:
        raise ValueError("unaccounted model usage")
    tokens = sum(
        count(mapping(value), key) for value in usage.values()
        for key in ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")
    )
    if event.get("subtype") == "success" and (models != usage.keys() or not tokens):
        raise ValueError("missing usage for successful turn")
    return tokens, Decimal(str(cost))


def _turns(
    trace: Path, session: str, plan: Plan, contexts: dict[str, str], *, require_complete_turn: bool = False,
) -> Iterator[tuple[int, Decimal]]:
    initialized = False
    turn_models: set[str] = set()
    allowed_models = {model for model, _ in plan.bindings.values()}
    for line in bounded_lines(trace / "events.jsonl"):
        if not line.strip():
            continue
        event = mapping(cast(object, json.loads(line)))
        if event.get("type") == "system" and event.get("subtype") == "init":
            if event.get("session_id") != session:
                raise ValueError("stop: session mismatch at initialization")
            if "claude-code@" + label(event.get("claude_code_version")) != plan.harness:
                raise ValueError("stop: harness mismatch")
            initialized = True
        elif event.get("type") == "assistant":
            parent = event.get("parent_tool_use_id")
            if parent is None and event.get("session_id") != session:
                raise ValueError("stop: router session mismatch")
            context = "root" if parent is None else label(parent)
            if parent is not None and context == "root":
                raise ValueError("stop: child used reserved router context")
            model = label(mapping(event.get("message")).get("model"))
            if model not in allowed_models:
                raise ValueError("stop: unexpected model")
            if parent is None and model != plan.bindings["cheese"][0]:
                raise ValueError("stop: missing router or unexpected model")
            turn_models.add(model)
            if contexts.setdefault(context, model) != model:
                raise ValueError("model changed in one context")
        elif event.get("type") == "result":
            if event.get("session_id") != session or event.get("permission_denials") != []:
                raise ValueError("stop: session mismatch or unverified permissions")
            if not initialized or "root" not in contexts:
                raise ValueError("stop: missing harness or router")
            yield turn_usage(event, turn_models)
            turn_models.clear()
    if not initialized:
        raise ValueError("stop: harness mismatch")
    if "root" not in contexts:
        raise ValueError("stop: missing router or unexpected model")
    if require_complete_turn and turn_models:
        raise ValueError("missing execution metadata or unaccounted model usage")


def usage_floor(trace: Path, session: str, plan: Plan) -> Row:
    dollars = Decimal(0)
    tokens = 0
    # An invalid suffix cannot erase earlier validated turns.
    with suppress(FileNotFoundError, ValueError, RecursionError):
        for turn_tokens, cost in _turns(trace, session, plan, {}):
            tokens += turn_tokens
            dollars += cost
    return {"tokens": tokens, "cents": math.ceil(dollars * 100)}


def measurements(trace: Path, session: str, plan: Plan, status: str) -> Row:
    contexts: dict[str, str] = {}
    dollars = Decimal(0)
    tokens = 0
    require_complete_turn = status in ("complete", "resume")
    for turn_tokens, cost in _turns(trace, session, plan, contexts, require_complete_turn=require_complete_turn):
        tokens += turn_tokens
        dollars += cost
    if require_complete_turn and not tokens:
        raise ValueError("missing execution metadata or unaccounted model usage")
    cents = math.ceil(dollars * 100)
    if tokens > MAX_TOKENS or cents > MAX_CENTS:
        raise ValueError("stop: exceeded reservation")
    if status == "resume" and (tokens == MAX_TOKENS or dollars * 100 == MAX_CENTS):
        raise ValueError("stop: exhausted reservation")
    return {"harness": plan.harness, "models": contexts, "tokens": tokens, "cents": cents}
