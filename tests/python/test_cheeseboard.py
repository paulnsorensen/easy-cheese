"""Offline tests for the /cheeseboard index, digest cache, and render."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from pathlib import Path
from typing import cast

import fromargs
import pytest

from easy_cheese.shared import paths
from easy_cheese.shared.wheypoint import discovery
from easy_cheese.shared.wheypoint.discovery_types import DiscoveryResult, Hit
from easy_cheese.skills.cheeseboard import board, commands

NOW = 1_800_000_000.0
DAY = 86400
Row = dict[str, object]


def _hit(
    ref: str,
    *,
    next_move: str = "age",
    status: str = "ok",
    age: int = 0,
    gates: tuple[str, ...] = (),
    rev: str = "rev-aaaa",
) -> Hit:
    return Hit(
        source="store",
        project="proj",
        ref=ref,
        status=status,
        next=next_move,
        orientation=f"{ref} orientation",
        updated=NOW - age * DAY,
        path=Path(f"/x/{ref}/record.json"),
        resume=Path(f"/x/{ref}/projections/3-{rev}.md"),
        revision_number=3,
        gates=gates,
    )


def _index(
    hits: list[Hit],
    *,
    include_done: bool = False,
    cache: dict[str, dict[str, object]] | None = None,
) -> Row:
    return board.build_index(
        hits, now=NOW, stale_days=7, include_done=include_done, batch_size=2, cache=cache or {}
    )


def _items(index: Row) -> list[Row]:
    return cast(list[Row], index["items"])


def _summary(index: Row) -> Row:
    return cast(Row, index["summary"])


def _batches(index: Row) -> list[list[Row]]:
    return cast(list[list[Row]], index["batches"])


def _strings(value: object) -> list[str]:
    return cast(list[str], value)


def test_lanes_follow_first_matching_rule() -> None:
    index = _index(
        [
            _hit("done", next_move="done", status="gated"),
            _hit("gated", status="gated", age=30),
            _hit("gate-entry", gates=("q-1",)),
            _hit("stale", age=8),
            _hit("ready", next_move="cure"),
            _hit("hold", next_move="hold"),
        ],
        include_done=True,
    )
    lanes = {str(item["work_id"]): str(item["lane"]) for item in _items(index)}
    assert lanes == {
        "done": "done",
        "gated": "gated",
        "gate-entry": "gated",
        "stale": "stale",
        "ready": "ready",
        "hold": "hold",
    }


def test_done_is_hidden_by_default_and_counted() -> None:
    summary = _summary(_index([_hit("a"), _hit("b", next_move="done")]))
    assert summary["total"] == 1
    assert summary["hidden_done"] == 1


def test_cache_key_pins_revision_so_a_new_revision_is_pending() -> None:
    cached: dict[str, dict[str, object]] = {
        "proj/a@rev-old": {"state": "old"},
        "proj/b@rev-b": {"state": "b"},
    }
    index = _index([_hit("a", rev="rev-new"), _hit("b", rev="rev-b")], cache=cached)
    pending = [str(entry["key"]) for batch in _batches(index) for entry in batch]
    assert pending == ["proj/a@rev-new"]
    assert _summary(index)["cached"] == 1


def test_batches_split_pending_records_by_batch_size() -> None:
    index = _index([_hit(f"w{n}") for n in range(5)])
    assert [len(batch) for batch in _batches(index)] == [2, 2, 1]


def _write(path: Path, data: object) -> Path:
    _ = path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_ingest_rejects_unexpected_and_malformed_digests(tmp_path: Path) -> None:
    good = {"key": "p/a@r", "state": "fine", "gate_questions": [], "decisions": ["d"], "links": []}
    planted = {"key": "p/other@r", "state": "planted"}
    broken = {"key": "p/b@r", "state": "", "links": "not a list"}
    batch = _write(tmp_path / "digest-01.json", {"digests": [good, planted, broken]})
    cache: dict[str, dict[str, object]] = {}
    report = board.ingest(cache, [batch], expected=["p/a@r", "p/b@r"])
    assert report["added"] == ["p/a@r"]
    assert report["missing"] == ["p/b@r"]
    assert set(cache) == {"p/a@r"}
    problems = " ".join(_strings(report["problems"]))
    assert "p/other@r: not a key this run asked for" in problems
    assert "p/b@r: state is missing" in problems
    assert "p/b@r: links must be a list of strings" in problems


def test_ingest_reports_unreadable_batch_file(tmp_path: Path) -> None:
    bad = tmp_path / "digest-01.json"
    _ = bad.write_text("{not json", encoding="utf-8")
    report = board.ingest({}, [bad], expected=["k"])
    assert report["missing"] == ["k"]
    assert _strings(report["problems"])


def test_unknown_work_ids_lists_citations_outside_the_index() -> None:
    synthesis: Row = {
        "themes": [{"title": "t", "work_ids": ["a", "ghost"]}],
        "pick_up_next": [{"work_id": "phantom", "why": "w"}, {"work_id": "a"}],
    }
    assert board.unknown_work_ids(synthesis, ["a"]) == ["ghost", "phantom"]


def test_render_escapes_record_and_synthesis_text() -> None:
    hit = _hit("a")
    digest: dict[str, object] = {"state": "<script>x</script>", "gate_questions": ["<b>q</b>"]}
    index = _index([hit], cache={board.cache_key(hit): digest})
    synthesis: Row = {"themes": [{"title": "<img src=x>", "summary": "s", "work_ids": ["a"]}]}
    page = board.render_html(index, synthesis)
    assert "<script>x</script>" not in page
    assert "&lt;script&gt;x&lt;/script&gt;" in page
    assert "<img src=x>" not in page
    assert "&lt;b&gt;q&lt;/b&gt;" in page


def test_markdown_escapes_table_pipes() -> None:
    hit = _hit("a")
    index = _index([hit], cache={board.cache_key(hit): {"state": "one | two"}})
    assert "one \\| two" in board.render_markdown(index, {})


def test_effective_scope_follows_flags_then_cwd(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "outside_git_repository", lambda: False)
    assert commands.effective_scope(None, []) == "project"
    assert commands.effective_scope("machine", []) == "machine"
    assert commands.effective_scope("project", ["k"]) == "machine"
    monkeypatch.setattr(paths, "outside_git_repository", lambda: True)
    assert commands.effective_scope(None, []) == "machine"


def test_effective_since_defaults_to_a_window() -> None:
    today = dt.date(2026, 12, 1)
    assert commands.effective_since(None, 14, today) == "2026-11-17"
    assert commands.effective_since(None, 0, today) is None
    assert commands.effective_since("2026-01-02", 14, today) == "2026-01-02"
    with pytest.raises(fromargs.CliError):
        _ = commands.effective_since("nope", 14, today)
    with pytest.raises(fromargs.CliError):
        _ = commands.effective_since(None, -1, today)


def _fake_discover(hits: list[Hit]) -> Callable[..., DiscoveryResult]:
    def fake(**_: object) -> DiscoveryResult:
        return DiscoveryResult(hits=tuple(hits))

    return fake


def _run_index(work: Path) -> Row:
    return commands.run_index(
        scope="project",
        project=None,
        since=None,
        days=0,
        stale_days=7,
        include_done=False,
        batch_size=20,
        work_dir=str(work),
    )


def test_index_run_clears_last_synthesis_and_render_flags_unknown_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(discovery, "discover", _fake_discover([_hit("a"), _hit("b")]))
    _ = _write(tmp_path / commands.SYNTHESIS, {"themes": [{"title": "old", "work_ids": ["gone"]}]})
    reply = _run_index(tmp_path)
    assert not (tmp_path / commands.SYNTHESIS).exists()
    batch = cast(list[dict[str, str]], reply["batches"])[0]
    pending = cast(list[Row], json.loads(Path(batch["pending"]).read_text(encoding="utf-8")))
    digests = [{"key": str(entry["key"]), "state": f"state {entry['key']}"} for entry in pending]
    _ = _write(Path(batch["digest"]), {"digests": digests})
    ingested = commands.run_ingest(work_dir=str(tmp_path))
    assert ingested["added"] == 2
    assert ingested["missing"] == []
    assert ingested["problems"] == []
    _ = _write(tmp_path / commands.SYNTHESIS, {"pick_up_next": [{"work_id": "a"}, {"work_id": "ghost"}]})
    rendered = commands.run_render(work_dir=str(tmp_path), synthesis=None)
    assert rendered["problems"] == ["synthesis cites ghost, which this board does not hold"]
    assert "state proj/a@rev-aaaa" in Path(str(rendered["markdown"])).read_text(encoding="utf-8")


def test_render_survives_malformed_synthesis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(discovery, "discover", _fake_discover([_hit("a")]))
    _ = _run_index(tmp_path)
    _ = (tmp_path / commands.SYNTHESIS).write_text("{broken", encoding="utf-8")
    rendered = commands.run_render(work_dir=str(tmp_path), synthesis=None)
    assert "rendered the index only" in _strings(rendered["problems"])[0]
    assert Path(str(rendered["html"])).is_file()
