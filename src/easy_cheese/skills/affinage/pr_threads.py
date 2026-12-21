#!/usr/bin/env python3
"""Fetch unanswered PR review threads and resolve threads for /affinage.

`pr-threads <pr>` prints JSON on stdout:

    {
      "pr": <number>, "repo": "<owner>/<repo>", "handle": str,
      "threads": [{"thread_id": str, "root_comment_id": int, "path": str,
                   "line": int | null, "author": str, "body": str, "url": str,
                   "outdated": bool}],
      "review_bodies": [{"review_id": int, "author": str, "state": str,
                         "body": str, "url": str}],
      "skipped": {"resolved": int, "answered": int, "outdated": int},
      "unresolved_count": int,
      "truncated": bool
    }

A thread is skipped as `resolved` when GitHub marks it resolved. It is skipped
as `answered` when the handle wrote any comment after the root comment; a later
bot comment does not reopen it. It is skipped as `outdated` when its root
comment has `position: null`, unless `--include-outdated` is set. The handle
comes from `--handle`, then `RESPOND_GH_HANDLE`, then `gh api user`, then
`git config user.name`. `truncated` is true when a GraphQL page limit is hit.

`resolve-thread <thread-node-id>` runs the resolveReviewThread mutation and
confirms `isResolved: true`.

Exit codes: 2 missing gh or unresolved handle/repo, 4 gh or API error or a
thread that stays unresolved.
"""

from __future__ import annotations

import json
import subprocess
from typing import cast

import fromargs

from easy_cheese.skills.affinage.post_reply import resolve_handle, resolve_repo

_THREADS_QUERY = (
    "query($owner:String!,$repo:String!,$pr:Int!){repository(owner:$owner,name:$repo){"
    "pullRequest(number:$pr){reviewThreads(first:100){pageInfo{hasNextPage} nodes{"
    "id isResolved isOutdated comments(first:100){pageInfo{hasNextPage} nodes{"
    "fullDatabaseId url body author{login}}}}}}}}"
)

_RESOLVE_MUTATION = (
    "mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}"
)

_Obj = dict[str, object]


def _gh_api(args: list[str]) -> str:
    """Run `gh api` and return stdout. Exit 2 when gh is missing, 4 on failure."""
    try:
        result = subprocess.run(
            ["gh", "api", *args], capture_output=True, text=True, check=False
        )
    except FileNotFoundError as exc:
        raise fromargs.CliError("gh CLI not found in PATH", exit_code=2) from exc
    if result.returncode != 0:
        raise fromargs.CliError(
            f"gh api {' '.join(args[:3])} failed (exit {result.returncode}): "
            + result.stderr.strip(),
            exit_code=4,
        )
    return result.stdout


def _parse_pages(raw: str) -> list[_Obj]:
    """Flatten `gh api --paginate` output: concatenated JSON arrays or one array of pages."""
    decoder = json.JSONDecoder()
    items: list[_Obj] = []
    pos = 0
    try:
        while pos < len(raw):
            if raw[pos].isspace():
                pos += 1
                continue
            value, pos = cast(tuple[object, int], decoder.raw_decode(raw, pos))
            stack: list[object] = [value]
            while stack:
                node = stack.pop(0)
                if isinstance(node, list):
                    stack = list(cast(list[object], node)) + stack
                elif isinstance(node, dict):
                    items.append(cast(_Obj, node))
    except json.JSONDecodeError as exc:
        raise fromargs.CliError(f"could not parse gh api JSON: {exc}", exit_code=4) from exc
    return items


def _dict(value: object) -> _Obj:
    return cast(_Obj, value) if isinstance(value, dict) else {}


def _list(value: object) -> list[object]:
    return cast(list[object], value) if isinstance(value, list) else []


def _str(value: object) -> str:
    return value if isinstance(value, str) else ""


def _login(node: _Obj, key: str) -> str:
    return _str(_dict(node.get(key)).get("login"))


def _graphql_threads(repo: str, pr: int) -> tuple[list[_Obj], bool]:
    owner, _, name = repo.partition("/")
    raw = _gh_api(
        ["graphql", "-F", f"owner={owner}", "-F", f"repo={name}", "-F", f"pr={pr}",
         "-f", f"query={_THREADS_QUERY}"]
    )
    try:
        data = cast(object, json.loads(raw))
    except json.JSONDecodeError as exc:
        raise fromargs.CliError(f"could not parse GraphQL JSON: {exc}", exit_code=4) from exc
    raw_threads = _dict(
        _dict(_dict(_dict(data).get("data")).get("repository")).get("pullRequest")
    ).get("reviewThreads")
    if not isinstance(raw_threads, dict):
        # A reply without the thread page is not an empty PR: fail closed so
        # affinage never reads "no unanswered threads" from an error reply.
        errors = _dict(data).get("errors")
        detail = f": {json.dumps(errors)[:300]}" if errors else ""
        raise fromargs.CliError(
            f"GraphQL reply has no reviewThreads for PR #{pr}{detail}", exit_code=4
        )
    threads = cast(_Obj, raw_threads)
    nodes = [_dict(n) for n in _list(threads.get("nodes"))]
    truncated = bool(_dict(threads.get("pageInfo")).get("hasNextPage"))
    for node in nodes:
        if _dict(_dict(node.get("comments")).get("pageInfo")).get("hasNextPage"):
            truncated = True
    return nodes, truncated


def _build_thread(node: _Obj, rest: dict[int, _Obj]) -> _Obj:
    root = _dict(_list(_dict(node.get("comments")).get("nodes"))[0])
    raw_id = root.get("fullDatabaseId")
    if not isinstance(raw_id, str) or not raw_id.isascii() or not raw_id.isdecimal() or int(raw_id) <= 0:
        raise fromargs.CliError(
            f"actionable thread {_str(node.get('id'))} has invalid fullDatabaseId: {raw_id!r}",
            exit_code=4,
        )
    root_id = int(raw_id)
    rest_root = rest.get(root_id, {})
    return {
        "thread_id": _str(node.get("id")),
        "root_comment_id": root_id,
        "path": _str(rest_root.get("path")),
        "line": rest_root.get("line") if isinstance(rest_root.get("line"), int) else None,
        "author": _login(root, "author"),
        "body": _str(root.get("body")),
        "url": _str(root.get("url")),
        "outdated": _is_outdated(node, rest_root),
    }


def _is_outdated(node: _Obj, rest_root: _Obj) -> bool:
    if rest_root:
        return rest_root.get("position") is None
    return bool(node.get("isOutdated"))


def _review_bodies(repo: str, pr: int, handle: str) -> list[_Obj]:
    reviews = _parse_pages(_gh_api(["--paginate", f"repos/{repo}/pulls/{pr}/reviews?per_page=100"]))
    seen: set[object] = set()
    out: list[_Obj] = []
    for review in reviews:
        review_id = review.get("id")
        body = _str(review.get("body"))
        author = _login(review, "user")
        if not body.strip() or review_id in seen or author.lower() == handle.lower():
            continue
        seen.add(review_id)
        out.append(
            {
                "review_id": review_id,
                "author": author,
                "state": _str(review.get("state")),
                "body": body,
                "url": _str(review.get("html_url")),
            }
        )
    return out


def pr_threads(pr: int, include_outdated: bool = False, handle: str = "") -> _Obj:
    """Fetch unanswered inline threads and review bodies for a PR.

    Parameters
    ----------
    pr
        PR number.
    include_outdated
        Keep threads whose root comment has position null.
    handle
        GitHub login whose replies answer a thread (default: resolved handle).
    """
    repo = resolve_repo()
    who = handle or resolve_handle()
    rest_comments = _parse_pages(_gh_api(["--paginate", f"repos/{repo}/pulls/{pr}/comments?per_page=100"]))
    rest: dict[int, _Obj] = {}
    for comment in rest_comments:
        comment_id = comment.get("id")
        if isinstance(comment_id, int):
            rest[comment_id] = comment
    nodes, truncated = _graphql_threads(repo, pr)

    skipped = {"resolved": 0, "answered": 0, "outdated": 0}
    threads: list[_Obj] = []
    for node in nodes:
        comments = [_dict(c) for c in _list(_dict(node.get("comments")).get("nodes"))]
        if not comments:
            continue
        if node.get("isResolved"):
            skipped["resolved"] += 1
        elif any(_login(c, "author").lower() == who.lower() for c in comments[1:]):
            skipped["answered"] += 1
        else:
            thread = _build_thread(node, rest)
            if thread["outdated"] and not include_outdated:
                skipped["outdated"] += 1
            else:
                threads.append(thread)
    return {
        "pr": pr,
        "repo": repo,
        "handle": who,
        "threads": threads,
        "review_bodies": _review_bodies(repo, pr, who),
        "skipped": skipped,
        "unresolved_count": len(threads),
        "truncated": truncated,
    }


def resolve_thread(thread_id: str) -> _Obj:
    """Resolve a review thread by GraphQL node id and confirm it is resolved.

    Parameters
    ----------
    thread_id
        GraphQL node id of the review thread.
    """
    raw = _gh_api(["graphql", "-F", f"id={thread_id}", "-f", f"query={_RESOLVE_MUTATION}"])
    try:
        data = cast(object, json.loads(raw))
    except json.JSONDecodeError as exc:
        raise fromargs.CliError(f"could not parse GraphQL JSON: {exc}", exit_code=4) from exc
    thread = _dict(
        _dict(_dict(_dict(data).get("data")).get("resolveReviewThread")).get("thread")
    )
    if thread.get("isResolved") is not True:
        raise fromargs.CliError(
            f"thread {thread_id} is not resolved after the mutation", exit_code=4
        )
    return {"thread_id": thread_id, "resolved": True}


def build_app() -> fromargs.App:
    return fromargs.App(
        "pr-threads",
        help="Fetch unanswered PR review threads and review bodies for /affinage.",
        help_formatter="plain",
        default_command=pr_threads,
    )


def build_resolve_app() -> fromargs.App:
    return fromargs.App(
        "resolve-thread",
        help="Resolve a PR review thread and confirm it is resolved.",
        help_formatter="plain",
        default_command=resolve_thread,
    )


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)


def resolve_main(argv: list[str] | None = None) -> int:
    return build_resolve_app().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
