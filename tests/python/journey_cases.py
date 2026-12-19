"""Read journey inputs without collecting the gate replay tests."""

import json
from pathlib import Path
from typing import NotRequired, TypedDict, cast


class _Case(TypedDict):
    id: str
    files: NotRequired[dict[str, str]]


def load_cases(skill: str) -> dict[str, dict[str, str]]:
    path = Path(__file__).resolve().parents[2] / "skills" / skill / "evals" / "journeys.json"
    cases = cast(list[_Case], json.loads(path.read_text(encoding="utf-8")))
    return {case["id"]: case.get("files", {}) for case in cases}
