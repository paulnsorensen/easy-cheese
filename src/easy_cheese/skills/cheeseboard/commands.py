"""Command surface for the cheeseboard application bundle.

Every command prints one JSON document and never writes a Wheypoint record.
Commands write only under the work directory (default
`<repo root>/.cheese/cheeseboard/`), so the parent agent keeps large payloads
out of its context and hands sub-agents file paths instead.
"""

from __future__ import annotations

import datetime as _dt
import json
import sys
import time
from pathlib import Path
from typing import Literal, cast

import fromargs

from easy_cheese.shared import paths
from easy_cheese.shared.bundle_commands import bundle_command, derive_command, dispatch
from easy_cheese.shared.wheypoint import discovery
from easy_cheese.skills.cheeseboard import board

INDEX = "index.json"
CACHE = "digests.json"
SYNTHESIS_INPUT = "synthesis-input.json"
SYNTHESIS = "synthesis.json"


def _work_dir(value: str | None) -> Path:
    """`--work-dir`, else `<repo root>/.cheese/cheeseboard`; outside a Git checkout,
    `<XDG data home>/cheeseboard`, so a run from `~` never writes `~/.cheese`."""
    if value:
        root = Path(value)
    elif paths.outside_git_repository():
        root = paths.xdg_data_home() / "cheeseboard"
    else:
        root = paths.resolve_repo_root(None) / ".cheese" / "cheeseboard"
    root.mkdir(parents=True, exist_ok=True)
    (root / "batches").mkdir(exist_ok=True)
    return root.resolve()


def _write(path: Path, data: object) -> None:
    _ = path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_index(work: Path) -> dict[str, object]:
    path = work / INDEX
    if not path.is_file():
        raise fromargs.CliError(f"index-missing: run `index` first; no {path}", exit_code=2)
    return cast(dict[str, object], board.load_json(path))


def _with_digests(index: dict[str, object], cache: dict[str, dict[str, object]]) -> None:
    for item in cast(list[dict[str, object]], index["items"]):
        item["digest"] = cache.get(str(item["key"]))


def effective_scope(scope: str | None, projects: list[str]) -> str:
    """`--project` implies machine; otherwise the cwd picks: a Git checkout reads
    its own project, anywhere else reads the whole machine."""
    if projects:
        return "machine"
    if scope is not None:
        return scope
    return "machine" if paths.outside_git_repository() else "project"


def effective_since(since: str | None, days: int, today: _dt.date) -> str | None:
    """An explicit `--since` wins; else `days` back from today; `days == 0` is no window."""
    if since is not None:
        try:
            _ = _dt.date.fromisoformat(since)
        except ValueError as exc:
            raise fromargs.CliError(f"--since: must be a YYYY-MM-DD date, not {since!r}", exit_code=2) from exc
        return since
    if days < 0:
        raise fromargs.CliError(f"--days: must be 0 or more, not {days}", exit_code=2)
    return None if days == 0 else (today - _dt.timedelta(days=days)).isoformat()


def run_index(
    *,
    scope: Literal["project", "machine"] | None,
    project: list[str] | None,
    since: str | None,
    days: int,
    stale_days: int,
    include_done: bool,
    batch_size: int,
    work_dir: str | None,
) -> dict[str, object]:
    if batch_size < 1 or stale_days < 0:
        raise fromargs.CliError("--batch-size must be >= 1 and --stale-days >= 0", exit_code=2)
    work = _work_dir(work_dir)
    chosen_scope = effective_scope(scope, project or [])
    chosen_since = effective_since(since, days, _dt.date.today())
    result = discovery.discover(
        scope=chosen_scope,
        start=Path.cwd(),
        projects=project or (),
        since=chosen_since,
    )
    cache = board.load_cache(work / CACHE)
    index = board.build_index(
        result.hits,
        now=time.time(),
        stale_days=stale_days,
        include_done=include_done,
        batch_size=batch_size,
        cache=cache,
    )
    index["scope"] = chosen_scope
    index["projects"] = project or []
    index["since"] = chosen_since
    batches = cast(list[list[dict[str, object]]], index.pop("batches"))
    # A new index starts a new run: drop the last run's batches and synthesis so
    # `render` never shows a synthesis written for other records.
    for stale in [*(work / "batches").glob("*.json"), work / SYNTHESIS, work / SYNTHESIS_INPUT]:
        stale.unlink(missing_ok=True)
    batch_files: list[dict[str, str]] = []
    for number, batch in enumerate(batches, start=1):
        pending = work / "batches" / f"pending-{number:02d}.json"
        _write(pending, batch)
        batch_files.append(
            {"pending": str(pending), "digest": str(work / "batches" / f"digest-{number:02d}.json")}
        )
    index["pending_keys"] = [entry["key"] for batch in batches for entry in batch]
    _write(work / INDEX, index)
    return {
        "work_dir": str(work),
        "scope": chosen_scope,
        "since": chosen_since,
        "summary": index["summary"],
        "batches": batch_files,
        "errors": list(result.errors),
    }


def run_ingest(*, work_dir: str | None) -> dict[str, object]:
    work = _work_dir(work_dir)
    index = _load_index(work)
    cache = board.load_cache(work / CACHE)
    report = board.ingest(
        cache,
        sorted((work / "batches").glob("digest-*.json")),
        expected=cast(list[str], index.get("pending_keys", [])),
    )
    _write(work / CACHE, cache)
    _with_digests(index, cache)
    compact = [
        {
            "key": item["key"],
            "project": item["project"],
            "work_id": item["work_id"],
            "lane": item["lane"],
            "next": item["next"],
            "age_days": item["age_days"],
            "edges_out": item["edges_out"],
            **(cast(dict[str, object], item["digest"]) if item["digest"] else {"state": item["orientation"]}),
        }
        for item in cast(list[dict[str, object]], index["items"])
    ]
    _write(work / SYNTHESIS_INPUT, compact)
    return {
        "work_dir": str(work),
        "added": len(cast(list[str], report["added"])),
        "problems": report["problems"],
        "missing": report["missing"],
        "synthesis_input": str(work / SYNTHESIS_INPUT),
        "synthesis_output": str(work / SYNTHESIS),
    }


def run_render(*, work_dir: str | None, synthesis: str | None) -> dict[str, object]:
    work = _work_dir(work_dir)
    index = _load_index(work)
    _with_digests(index, board.load_cache(work / CACHE))
    synthesis_path = Path(synthesis) if synthesis else work / SYNTHESIS
    synthesis_data: dict[str, object] = {}
    problems: list[str] = []
    if not synthesis_path.is_file():
        problems = [f"no synthesis at {synthesis_path}; rendered the index only"]
    else:
        try:
            loaded = board.load_json(synthesis_path)
        except (OSError, ValueError) as exc:
            loaded = None
            problems = [f"{synthesis_path}: {exc}; rendered the index only"]
        if loaded is not None:
            problems = board.synthesis_problems(loaded)
            if not problems:
                synthesis_data = cast(dict[str, object], loaded)
                known = (str(i["work_id"]) for i in cast(list[dict[str, object]], index["items"]))
                problems = [
                    f"synthesis cites {work_id}, which this board does not hold"
                    for work_id in board.unknown_work_ids(synthesis_data, known)
                ]
    md_path, html_path = work / "board.md", work / "board.html"
    _ = md_path.write_text(board.render_markdown(index, synthesis_data), encoding="utf-8")
    _ = html_path.write_text(board.render_html(index, synthesis_data), encoding="utf-8")
    return {"markdown": str(md_path), "html": str(html_path), "problems": problems}


def build_app() -> fromargs.App:
    app = fromargs.App(
        "cheeseboard",
        help="Index, digest-merge, and render a read-only Wheypoint overview.",
        help_formatter="plain",
    )

    def index(
        *,
        scope: Literal["project", "machine"] | None = None,
        project: list[str] | None = None,
        since: str | None = None,
        days: int = 14,
        stale_days: int = 7,
        include_done: bool = False,
        batch_size: int = 20,
        work_dir: str | None = None,
    ) -> dict[str, object]:
        """Index Wheypoint records into lanes and write digest batch files.

        Parameters
        ----------
        scope
            this project's records or the whole machine (default: this project
            inside a Git checkout, else the whole machine)
        project
            limit to this project key (repeatable; implies --scope machine)
        since
            keep records updated on YYYY-MM-DD or later (overrides --days)
        days
            keep records updated in the last N days (default 14; 0 keeps all)
        stale_days
            an ungated, unfinished record older than this is stale (default 7)
        include_done
            keep records whose next move is done
        batch_size
            records per digest batch (default 20)
        work_dir
            output directory (default: `<repo root>`/.cheese/cheeseboard; outside
            a Git checkout, `<XDG data home>`/cheeseboard)
        """
        return {"ok": True, "command": "index", **run_index(
            scope=scope, project=project, since=since, days=days, stale_days=stale_days,
            include_done=include_done, batch_size=batch_size, work_dir=work_dir,
        )}

    def ingest(*, work_dir: str | None = None) -> dict[str, object]:
        """Merge sub-agent digest files into the cache and write the synthesis input.

        Parameters
        ----------
        work_dir
            output directory (default: `<repo root>`/.cheese/cheeseboard; outside
            a Git checkout, `<XDG data home>`/cheeseboard)
        """
        return {"ok": True, "command": "ingest", **run_ingest(work_dir=work_dir)}

    def render(*, work_dir: str | None = None, synthesis: str | None = None) -> dict[str, object]:
        """Render board.md and board.html from the index, cache, and synthesis.

        Parameters
        ----------
        work_dir
            output directory (default: `<repo root>`/.cheese/cheeseboard; outside
            a Git checkout, `<XDG data home>`/cheeseboard)
        synthesis
            synthesis JSON file (default: `<work dir>`/synthesis.json)
        """
        return {"ok": True, "command": "render", **run_render(work_dir=work_dir, synthesis=synthesis)}

    _ = app.command(index, name="index")
    _ = app.command(ingest, name="ingest")
    _ = app.command(render, name="render")
    return app


def _run(name: str, argv: list[str]) -> int:
    return build_app().run([name, *argv])


@bundle_command("index")
def _index(argv: list[str]) -> int:
    return _run("index", argv)


@bundle_command("ingest")
def _ingest(argv: list[str]) -> int:
    return _run("ingest", argv)


@bundle_command("render")
def _render(argv: list[str]) -> int:
    return _run("render", argv)


COMMANDS = (
    derive_command(_index, "Index Wheypoint records into lanes and write digest batch files"),
    derive_command(_ingest, "Merge sub-agent digest files into the cache and write the synthesis input"),
    derive_command(_render, "Render board.md and board.html from the index, cache, and synthesis"),
)


def main(argv: list[str] | None = None) -> int:
    return dispatch(COMMANDS, sys.argv[1:] if argv is None else argv)
