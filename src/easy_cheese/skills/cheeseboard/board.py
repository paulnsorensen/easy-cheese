"""Deterministic cheeseboard core: lanes, counts, batches, digest cache, render.

The skill's sub-agents write digests and one synthesis; this module owns every
count, sort, lane, and rendered byte. It never writes a Wheypoint record.
"""

from __future__ import annotations

import datetime as _dt
import html
import json
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import cast

from easy_cheese.shared.wheypoint.discovery_types import Hit

LANES = ("gated", "ready", "stale", "hold", "done")
READY_MOVES = frozenset(
    {"mold", "cook", "press", "age", "cure", "affinage", "briesearch", "culture", "tasks"}
)
DIGEST_LIST_KEYS = ("gate_questions", "decisions", "links")
SYNTHESIS_KEYS = ("themes", "duplicates", "pick_up_next", "wiki_candidates")

Item = dict[str, object]


def revision_id(hit: Hit) -> str | None:
    """The revision id a store projection path carries (`<n>-<revision_id>.md`)."""
    if hit.source != "store":
        return None
    _, _, rev = hit.resume.stem.partition("-")
    return rev or None


def cache_key(hit: Hit) -> str:
    """One key per immutable record state; a new revision gets a new key."""
    rev = revision_id(hit)
    if rev is not None:
        return f"{hit.project}/{hit.ref}@{rev}"
    return f"note:{hit.project}/{hit.ref}@{int(hit.updated)}"


def lane(hit: Hit, *, age_days: int, stale_days: int) -> str:
    if hit.next == "done":
        return "done"
    if hit.status == "gated" or hit.gates:
        return "gated"
    if age_days > stale_days:
        return "stale"
    if hit.next in READY_MOVES:
        return "ready"
    return "hold"


def _iso(epoch: float) -> str:
    return _dt.datetime.fromtimestamp(epoch, tz=_dt.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _sort_key(item: Item) -> tuple[int, int, str]:
    return (LANES.index(str(item["lane"])), cast(int, item["age_days"]), str(item["key"]))


def build_index(
    hits: Iterable[Hit],
    *,
    now: float,
    stale_days: int,
    include_done: bool,
    batch_size: int,
    cache: Mapping[str, Mapping[str, object]],
) -> dict[str, object]:
    """The board index: one item per hit, lane counts, and digest batches.

    Only items without a cached digest for their exact revision go into
    `batches`, so a rerun digests only records that changed.
    """
    items: list[Item] = []
    hidden_done = 0
    for hit in hits:
        age_days = max(0, int((now - hit.updated) // 86400))
        item_lane = lane(hit, age_days=age_days, stale_days=stale_days)
        if item_lane == "done" and not include_done:
            hidden_done += 1
            continue
        key = cache_key(hit)
        items.append(
            {
                "key": key,
                "source": hit.source,
                "project": hit.project,
                "work_id": hit.ref,
                "revision_id": revision_id(hit),
                "status": hit.status,
                "next": hit.next,
                "lane": item_lane,
                "orientation": hit.orientation,
                "updated": _iso(hit.updated),
                "age_days": age_days,
                "gates": list(hit.gates),
                "edges_out": [{"kind": k, "to": t} for k, t in hit.edges_out],
                "edges_in": [{"kind": k, "source": s} for k, s in hit.edges_in],
                "resume": str(hit.resume),
                "digest": cache.get(key),
            }
        )
    items.sort(key=_sort_key)
    pending = [
        {"key": i["key"], "project": i["project"], "work_id": i["work_id"], "resume": i["resume"]}
        for i in items
        if i["digest"] is None
    ]
    batches = [pending[n : n + batch_size] for n in range(0, len(pending), batch_size)]
    by_project: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for i in items:
        by_project[str(i["project"])][str(i["lane"])] += 1
    return {
        "generated": _iso(now),
        "stale_days": stale_days,
        "summary": {
            "total": len(items),
            "hidden_done": hidden_done,
            "by_lane": {name: sum(1 for i in items if i["lane"] == name) for name in LANES},
            "by_next": dict(Counter(str(i["next"]) for i in items).most_common()),
            "by_project": {
                project: dict(counts)
                for project, counts in sorted(
                    by_project.items(), key=lambda kv: (-sum(kv[1].values()), kv[0])
                )
            },
            "cached": len(items) - len(pending),
            "pending": len(pending),
        },
        "items": items,
        "batches": batches,
    }


def load_json(path: Path) -> object:
    return cast(object, json.loads(path.read_text(encoding="utf-8")))


def load_cache(path: Path) -> dict[str, dict[str, object]]:
    if not path.is_file():
        return {}
    data = load_json(path)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the digest cache must be a JSON object")
    return {
        str(k): cast(dict[str, object], v)
        for k, v in cast(dict[object, object], data).items()
        if isinstance(v, dict)
    }


def digest_problems(digest: object) -> list[str]:
    """Every way one sub-agent digest breaks the digest shape."""
    if not isinstance(digest, dict):
        return ["digest is not an object"]
    fields = cast(dict[str, object], digest)
    problems: list[str] = []
    key = fields.get("key")
    if not isinstance(key, str) or not key:
        problems.append("key is missing")
    state = fields.get("state")
    if not isinstance(state, str) or not state.strip():
        problems.append(f"{key}: state is missing")
    for name in DIGEST_LIST_KEYS:
        value = fields.get(name, [])
        if not isinstance(value, list) or not all(
            isinstance(v, str) for v in cast(list[object], value)
        ):
            problems.append(f"{key}: {name} must be a list of strings")
    return problems


def ingest(
    cache: dict[str, dict[str, object]],
    batch_files: Sequence[Path],
    *,
    expected: Iterable[str],
) -> dict[str, object]:
    """Merge valid batch digests into `cache`; report invalid, unexpected, and missing keys.

    Only keys this run's `index` handed out are accepted, so a sub-agent that
    invents or mistypes a key cannot plant a digest for another record.
    """
    wanted = set(expected)
    added: list[str] = []
    problems: list[str] = []
    for path in batch_files:
        try:
            data = load_json(path)
        except (OSError, ValueError) as exc:
            problems.append(f"{path}: {exc}")
            continue
        digests = cast(dict[str, object], data).get("digests") if isinstance(data, dict) else data
        if not isinstance(digests, list):
            problems.append(f"{path}: expected a list or an object with digests")
            continue
        for digest in cast(list[object], digests):
            found = digest_problems(digest)
            if found:
                problems.extend(f"{path.name}: {p}" for p in found)
                continue
            fields = cast(dict[str, object], digest)
            key = str(fields["key"])
            if key not in wanted:
                problems.append(f"{path.name}: {key}: not a key this run asked for")
                continue
            entry: dict[str, object] = {"state": str(fields["state"]).strip()}
            for name in DIGEST_LIST_KEYS:
                entry[name] = list(cast(list[str], fields.get(name, [])))
            cache[key] = entry
            added.append(key)
    missing = sorted(wanted - set(cache))
    return {"added": added, "problems": problems, "missing": missing}


def synthesis_problems(synthesis: object) -> list[str]:
    """Structural problems; any one of them drops the synthesis from the board."""
    if not isinstance(synthesis, dict):
        return ["synthesis is not an object"]
    fields = cast(dict[str, object], synthesis)
    return [
        f"{name} must be a list"
        for name in SYNTHESIS_KEYS
        if not isinstance(fields.get(name, []), list)
    ]


def unknown_work_ids(synthesis: Mapping[str, object], known: Iterable[str]) -> list[str]:
    """Work ids the synthesis cites that the index does not hold, in first-seen order."""
    known_set = set(known)
    unknown: list[str] = []
    for name in SYNTHESIS_KEYS:
        for entry in _entries(synthesis, name):
            ids = entry.get("work_ids")
            cited = cast(list[object], ids) if isinstance(ids, list) else [entry.get("work_id")]
            for work_id in cited:
                if work_id is not None and str(work_id) not in known_set and str(work_id) not in unknown:
                    unknown.append(str(work_id))
    return unknown


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _md(value: object) -> str:
    return ("" if value is None else str(value)).replace("|", "\\|").replace("\n", " ")


def _resume_cmd(item: Mapping[str, object]) -> str:
    return f"/cheese --continue {item['work_id']}"


def _entries(synthesis: Mapping[str, object], name: str) -> list[dict[str, object]]:
    value = synthesis.get(name, [])
    if not isinstance(value, list):
        return []
    return [cast(dict[str, object], v) for v in cast(list[object], value) if isinstance(v, dict)]


def _ids(entry: Mapping[str, object]) -> str:
    ids = entry.get("work_ids")
    if isinstance(ids, list):
        return ", ".join(str(i) for i in cast(list[object], ids))
    return str(entry.get("work_id") or "")


def _digest(item: Mapping[str, object]) -> dict[str, object]:
    digest = item.get("digest")
    return cast(dict[str, object], digest) if isinstance(digest, dict) else {}


def _scope_line(index: Mapping[str, object]) -> str:
    projects = cast(list[str], index.get("projects") or [])
    where = ", ".join(projects) if projects else f"{index.get('scope', 'machine')} scope"
    since = index.get("since")
    return f"{where}, since {since}" if since else f"{where}, all time"


def _parts(index: Mapping[str, object]) -> tuple[dict[str, object], dict[str, int], list[Item]]:
    summary = cast(dict[str, object], index["summary"])
    return summary, cast(dict[str, int], summary["by_lane"]), cast(list[Item], index["items"])


_MD_SECTIONS: tuple[tuple[str, str, Callable[[dict[str, object]], str]], ...] = (
    ("pick_up_next", "Pick up next", lambda e: f"`{_ids(e)}` — {_md(e.get('why'))}"),
    ("themes", "Themes", lambda e: f"**{_md(e.get('title'))}** ({_ids(e)}) — {_md(e.get('summary'))}"),
    (
        "duplicates",
        "Duplicate or superseded candidates",
        lambda e: f"{_ids(e)} — {_md(e.get('reason'))} → {_md(e.get('suggest'))}",
    ),
    (
        "wiki_candidates",
        "Wiki promotion candidates",
        lambda e: f"**{_md(e.get('topic'))}** ({_ids(e)}) — {_md(e.get('why'))}",
    ),
)


def render_markdown(index: Mapping[str, object], synthesis: Mapping[str, object]) -> str:
    summary, lanes, items = _parts(index)
    out = [
        "# Cheeseboard",
        "",
        f"Generated {index['generated']}. {_scope_line(index)}. {summary['total']} records shown; "
        + f"{summary['hidden_done']} done records hidden; stale after {index['stale_days']} days.",
        "",
        "| " + " | ".join(LANES) + " |",
        "|" + "---|" * len(LANES),
        "| " + " | ".join(str(lanes.get(n, 0)) for n in LANES) + " |",
        "",
    ]
    for name, title, fmt in _MD_SECTIONS:
        entries = _entries(synthesis, name)
        if entries:
            out += [f"## {title}", "", *(f"- {fmt(e)}" for e in entries), ""]
    out += [
        "## Records",
        "",
        "| lane | project | work id | next | age (d) | state | resume |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in items:
        state = _digest(item).get("state") or item.get("orientation")
        out.append(
            f"| {item['lane']} | {_md(item['project'])} | {_md(item['work_id'])} | {item['next']} "
            + f"| {item['age_days']} | {_md(state)} | `{_resume_cmd(item)}` |"
        )
    return "\n".join(out) + "\n"


# Conductor injects these theme variables; the fallbacks keep a plain browser readable.
_CSS = """
:root{color-scheme:light dark}
body{margin:0;padding:24px;background:var(--background,light-dark(#faf8f3,#1c1b19));color:var(--foreground,light-dark(#2b2a27,#e8e4da));font-family:var(--font-sans,system-ui,sans-serif)}
h1{margin:0 0 4px}.muted{color:var(--muted-foreground,inherit);opacity:.8}
.tiles{display:flex;gap:12px;margin:16px 0;flex-wrap:wrap}
.tile,.card{background:var(--card,light-dark(#fff,#262522));color:var(--card-foreground,inherit);border:1px solid var(--border,light-dark(#e6e1d6,#3a3833));border-radius:var(--radius,10px)}
.tile{padding:10px 16px;min-width:90px}.tile b{display:block;font-size:24px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}
.card{padding:12px 16px}.card h3{margin:0 0 6px;font-size:15px}
table{border-collapse:collapse;width:100%;margin-top:8px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--border,#8884);vertical-align:top}
code{font-size:12px}
.lane{font-size:11px;padding:2px 6px;border-radius:6px;background:color-mix(in oklab,var(--muted-foreground,#888) 18%,transparent)}
.lane-gated{background:color-mix(in oklab,var(--warning,#e8a05c) 30%,transparent)}
.lane-ready{background:color-mix(in oklab,var(--success,#5cae6a) 30%,transparent)}
.lane-done{background:color-mix(in oklab,var(--info,#7a6cc7) 30%,transparent)}
input{padding:6px 10px;border-radius:8px;border:1px solid var(--input,#ccc);background:transparent;color:inherit;width:280px}
"""

_JS = """
document.getElementById('q').addEventListener('input',e=>{const q=e.target.value.toLowerCase();
for(const r of document.querySelectorAll('#records tbody tr')){r.style.display=r.textContent.toLowerCase().includes(q)?'':'none'}});
"""


def _cards(synthesis: Mapping[str, object], name: str, title_key: str, body_key: str) -> str:
    entries = _entries(synthesis, name)
    if not entries:
        return "<p class=muted>None.</p>"
    return "<div class=grid>" + "".join(
        f"<div class=card><h3>{_esc(e.get(title_key) or _ids(e))}</h3>"
        + f"<div>{_esc(e.get(body_key))}</div>"
        + (f"<div class=muted>→ {_esc(e.get('suggest'))}</div>" if e.get("suggest") else "")
        + f"<div class=muted><code>{_esc(_ids(e))}</code></div></div>"
        for e in entries
    ) + "</div>"


def _row(item: Item) -> str:
    digest = _digest(item)
    questions = cast(list[object], digest.get("gate_questions") or [])
    gates = "".join(f"<li>{_esc(q)}</li>" for q in questions)
    return (
        f"<tr><td><span class='lane lane-{_esc(item['lane'])}'>{_esc(item['lane'])}</span></td>"
        + f"<td>{_esc(item['project'])}</td><td><code>{_esc(item['work_id'])}</code></td>"
        + f"<td>{_esc(item['next'])}</td><td>{_esc(item['age_days'])}</td>"
        + f"<td>{_esc(digest.get('state') or item['orientation'])}"
        + (f"<ul>{gates}</ul>" if gates else "")
        + f"</td><td><code>{_esc(_resume_cmd(item))}</code></td></tr>"
    )


def render_html(index: Mapping[str, object], synthesis: Mapping[str, object]) -> str:
    summary, lanes, items = _parts(index)
    tiles = "".join(
        f"<div class=tile><b>{_esc(lanes.get(n, 0))}</b>{_esc(n)}</div>" for n in LANES
    )
    return (
        "<!doctype html><html><head><meta charset=utf-8><title>Cheeseboard</title>"
        + f"<style>{_CSS}</style></head><body>"
        + "<h1>Cheeseboard</h1>"
        + f"<div class=muted>Generated {_esc(index['generated'])} · {_esc(_scope_line(index))} · {_esc(summary['total'])} records · "
        + f"{_esc(summary['hidden_done'])} done hidden · stale after {_esc(index['stale_days'])} days</div>"
        + f"<div class=tiles>{tiles}</div>"
        + "<h2>Pick up next</h2>" + _cards(synthesis, "pick_up_next", "work_id", "why")
        + "<h2>Themes</h2>" + _cards(synthesis, "themes", "title", "summary")
        + "<h2>Duplicate or superseded candidates</h2>" + _cards(synthesis, "duplicates", "title", "reason")
        + "<h2>Wiki promotion candidates</h2>" + _cards(synthesis, "wiki_candidates", "topic", "why")
        + "<h2>Records</h2><input id=q placeholder='Filter records'>"
        + "<table id=records><thead><tr><th>lane</th><th>project</th><th>work id</th><th>next</th>"
        + "<th>age (d)</th><th>state</th><th>resume</th></tr></thead><tbody>"
        + "".join(_row(item) for item in items)
        + f"</tbody></table><script>{_JS}</script></body></html>\n"
    )
