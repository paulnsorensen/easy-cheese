"""Tests for the affinage pr-threads and resolve-thread commands (fake gh)."""

from __future__ import annotations

import json
import subprocess
from typing import cast

import fromargs
import pytest

from easy_cheese.skills.affinage import pr_threads

HANDLE = "me"


class _Proc:
    def __init__(self, stdout: str = "", returncode: int = 0, stderr: str = "") -> None:
        self.stdout: str = stdout
        self.returncode: int = returncode
        self.stderr: str = stderr


def _comment(cid: int, login: str, body: str = "b") -> dict[str, object]:
    return {"fullDatabaseId": str(cid), "url": f"https://x/{cid}", "body": body, "author": {"login": login}}


def _thread(
    tid: str, comments: list[dict[str, object]], *, resolved: bool = False, more: bool = False
) -> dict[str, object]:
    return {
        "id": tid,
        "isResolved": resolved,
        "isOutdated": False,
        "comments": {"pageInfo": {"hasNextPage": more}, "nodes": comments},
    }


def _rest(cid: int, position: int | None = 3) -> dict[str, object]:
    return {"id": cid, "path": f"f{cid}.py", "line": 7, "position": position}


def _graphql(threads: list[dict[str, object]], *, more: bool = False) -> str:
    page = {"pageInfo": {"hasNextPage": more}, "nodes": threads}
    return json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": page}}}})


def _install(
    monkeypatch: pytest.MonkeyPatch,
    *,
    threads: list[dict[str, object]],
    comments: list[dict[str, object]],
    reviews: list[dict[str, object]] | None = None,
    more: bool = False,
    calls: list[list[str]] | None = None,
) -> None:
    monkeypatch.delenv("RESPOND_GH_HANDLE", raising=False)

    def run(cmd: list[str], **_kw: object) -> _Proc:
        if calls is not None:
            calls.append(cmd)
        if cmd[:3] == ["gh", "repo", "view"]:
            return _Proc("o/r\n")
        if cmd[:4] == ["gh", "api", "user", "--jq"]:
            return _Proc(HANDLE + "\n")
        if cmd[:3] == ["gh", "api", "graphql"]:
            return _Proc(_graphql(threads, more=more))
        if cmd[:3] == ["gh", "api", "--paginate"] and cmd[3].startswith("repos/o/r/pulls/884/comments"):
            # two concatenated pages, as gh --paginate prints them
            return _Proc(json.dumps(comments[:1]) + json.dumps(comments[1:]))
        if cmd[:3] == ["gh", "api", "--paginate"] and cmd[3].startswith("repos/o/r/pulls/884/reviews"):
            return _Proc(json.dumps(reviews or []))
        raise AssertionError(f"unmocked: {cmd}")

    monkeypatch.setattr(subprocess, "run", run)


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, object]:
    assert pr_threads.main(["884", *argv]) == 0
    return cast(dict[str, object], json.loads(capsys.readouterr().out))


def _ids(out: dict[str, object]) -> list[str]:
    return [cast(str, t["thread_id"]) for t in cast(list[dict[str, object]], out["threads"])]


def test_open_thread_is_returned_with_fields(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev", "fix this")])],
        comments=[_rest(1), _rest(99)],
    )
    out = _run(capsys)
    assert out["repo"] == "o/r"
    assert out["handle"] == HANDLE
    assert out["unresolved_count"] == 1
    assert out["truncated"] is False
    assert out["threads"] == [
        {
            "thread_id": "T1",
            "root_comment_id": 1,
            "path": "f1.py",
            "line": 7,
            "author": "rev",
            "body": "fix this",
            "url": "https://x/1",
            "outdated": False,
        }
    ]


def test_full_database_id_above_int_max_joins_rest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cid = 2_147_483_648
    calls: list[list[str]] = []
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(cid, "rev")])],
        comments=[_rest(cid)],
        calls=calls,
    )
    thread = cast(list[dict[str, object]], _run(capsys)["threads"])[0]
    assert thread["root_comment_id"] == cid
    assert thread["path"] == f"f{cid}.py"
    assert thread["outdated"] is False
    assert any("fullDatabaseId" in arg for call in calls for arg in call)
    assert [call[3] for call in calls if call[:3] == ["gh", "api", "--paginate"]] == [
        "repos/o/r/pulls/884/comments?per_page=100",
        "repos/o/r/pulls/884/reviews?per_page=100",
    ]


@pytest.mark.parametrize("value", [None, "", "0", "abc", "-1", True])
def test_actionable_root_without_valid_id_fails(
    monkeypatch: pytest.MonkeyPatch, value: object
) -> None:
    root = _comment(1, "rev")
    root["fullDatabaseId"] = value
    _install(monkeypatch, threads=[_thread("T1", [root])], comments=[_rest(1)])
    with pytest.raises(fromargs.CliError, match="fullDatabaseId") as exc:
        _ = pr_threads.pr_threads(884, handle=HANDLE)
    assert exc.value.exit_code == 4


def test_outdated_filtered_by_default_and_kept_with_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev")]), _thread("T2", [_comment(2, "rev")])],
        comments=[_rest(1), _rest(2, position=None)],
    )
    out = _run(capsys)
    assert _ids(out) == ["T1"]
    assert out["skipped"] == {"resolved": 0, "answered": 0, "outdated": 1}
    out = _run(capsys, "--include-outdated")
    assert _ids(out) == ["T1", "T2"]
    assert out["skipped"] == {"resolved": 0, "answered": 0, "outdated": 0}
    assert cast(list[dict[str, object]], out["threads"])[1]["outdated"] is True


def test_resolved_thread_is_skipped(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev")], resolved=True)],
        comments=[_rest(1)],
    )
    out = _run(capsys)
    assert out["threads"] == []
    assert out["skipped"] == {"resolved": 1, "answered": 0, "outdated": 0}


def test_thread_the_handle_replied_to_is_skipped(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[
            _thread("T1", [_comment(1, "rev"), _comment(2, HANDLE)]),
            _thread("T2", [_comment(3, "rev"), _comment(4, "other")]),
        ],
        comments=[_rest(1), _rest(3)],
    )
    out = _run(capsys)
    assert _ids(out) == ["T2"]
    assert out["skipped"] == {"resolved": 0, "answered": 1, "outdated": 0}


def test_bot_ack_after_handle_reply_stays_answered(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[
            _thread(
                "T1",
                [_comment(1, "rev"), _comment(2, HANDLE), _comment(3, "bot[bot]", "ack")],
            )
        ],
        comments=[_rest(1)],
    )
    out = _run(capsys, "--handle", HANDLE)
    assert out["threads"] == []
    assert out["skipped"] == {"resolved": 0, "answered": 1, "outdated": 0}


def test_review_bodies_dedupe_and_skip_empty_and_own(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def review(rid: int, body: str, login: str = "rev") -> dict[str, object]:
        return {
            "id": rid,
            "body": body,
            "state": "COMMENTED",
            "user": {"login": login},
            "html_url": f"https://x/r{rid}",
        }

    _install(
        monkeypatch,
        threads=[],
        comments=[],
        reviews=[
            review(10, "please change"),
            review(10, "please change"),
            review(11, ""),
            review(12, "   "),
            review(13, "mine", HANDLE),
        ],
    )
    out = _run(capsys)
    assert out["review_bodies"] == [
        {
            "review_id": 10,
            "author": "rev",
            "state": "COMMENTED",
            "body": "please change",
            "url": "https://x/r10",
        }
    ]


@pytest.mark.parametrize("page_more,comment_more", [(True, False), (False, True)])
def test_truncated_flag_when_a_page_limit_is_hit(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    page_more: bool,
    comment_more: bool,
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev")], more=comment_more)],
        comments=[_rest(1)],
        more=page_more,
    )
    assert _run(capsys)["truncated"] is True


def test_missing_gh_exits_two(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object, **_k: object) -> _Proc:
        raise FileNotFoundError("gh")

    monkeypatch.setattr(subprocess, "run", boom)
    with pytest.raises(fromargs.CliError) as exc:
        _ = pr_threads.pr_threads(884, handle=HANDLE)
    assert exc.value.exit_code == 2


def test_api_error_exits_four(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(cmd: list[str], **_k: object) -> _Proc:
        if cmd[:3] == ["gh", "repo", "view"]:
            return _Proc("o/r\n")
        return _Proc("", returncode=1, stderr="HTTP 404")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(fromargs.CliError) as exc:
        _ = pr_threads.pr_threads(884, handle=HANDLE)
    assert exc.value.exit_code == 4


def _resolve_fake(monkeypatch: pytest.MonkeyPatch, resolved: object) -> list[list[str]]:
    calls: list[list[str]] = []
    payload = {"data": {"resolveReviewThread": {"thread": {"isResolved": resolved}}}}

    def run(cmd: list[str], **_k: object) -> _Proc:
        calls.append(cmd)
        return _Proc(json.dumps(payload))

    monkeypatch.setattr(subprocess, "run", run)
    return calls


def test_resolve_thread_success(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = _resolve_fake(monkeypatch, True)
    assert pr_threads.resolve_main(["PRRT_abc"]) == 0
    assert json.loads(capsys.readouterr().out) == {"thread_id": "PRRT_abc", "resolved": True}
    assert calls[0][:3] == ["gh", "api", "graphql"]
    assert "id=PRRT_abc" in calls[0]
    assert any("resolveReviewThread" in part for part in calls[0])


def test_resolve_thread_unresolved_exits_four(monkeypatch: pytest.MonkeyPatch) -> None:
    _ = _resolve_fake(monkeypatch, False)
    with pytest.raises(fromargs.CliError) as exc:
        _ = pr_threads.resolve_thread("PRRT_abc")
    assert exc.value.exit_code == 4
    assert "not resolved" in str(exc.value)


def test_resolve_thread_api_failure_exits_four(monkeypatch: pytest.MonkeyPatch) -> None:

    def run(*_a: object, **_k: object) -> _Proc:
        return _Proc("", returncode=1, stderr="boom")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(fromargs.CliError) as exc:
        _ = pr_threads.resolve_thread("PRRT_abc")
    assert exc.value.exit_code == 4


# ---- press r1 attacks ------------------------------------------------------


def test_handle_match_is_case_insensitive(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev"), _comment(2, "ME")])],
        comments=[_rest(1)],
    )
    out = _run(capsys)
    assert out["threads"] == []
    assert out["skipped"] == {"resolved": 0, "answered": 1, "outdated": 0}


def test_explicit_handle_overrides_the_resolved_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev"), _comment(2, HANDLE)])],
        comments=[_rest(1)],
    )
    out = _run(capsys, "--handle", "someone-else")
    assert out["handle"] == "someone-else"
    assert _ids(out) == ["T1"]


def test_a_root_comment_by_the_handle_is_not_an_answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, HANDLE)])],
        comments=[_rest(1)],
    )
    assert _ids(_run(capsys)) == ["T1"]


def test_a_reply_by_a_deleted_user_does_not_count_as_an_answer_or_crash(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ghost: dict[str, object] = {"fullDatabaseId": "2", "url": "u", "body": "b", "author": None}
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev"), ghost])],
        comments=[_rest(1)],
    )
    assert _ids(_run(capsys)) == ["T1"]


def test_resolved_wins_over_answered_in_the_skip_counts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[
            _thread("T1", [_comment(1, "rev"), _comment(2, HANDLE)], resolved=True)
        ],
        comments=[_rest(1)],
    )
    assert _run(capsys)["skipped"] == {"resolved": 1, "answered": 0, "outdated": 0}


def test_answered_thread_is_not_counted_as_outdated(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev"), _comment(2, HANDLE)])],
        comments=[_rest(1, position=None)],
    )
    assert _run(capsys)["skipped"] == {"resolved": 0, "answered": 1, "outdated": 0}


def test_outdated_falls_back_to_graphql_when_the_rest_comment_is_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stale = _thread("T1", [_comment(1, "rev")])
    stale["isOutdated"] = True
    _install(monkeypatch, threads=[stale], comments=[_rest(99)])
    out = _run(capsys)
    assert out["threads"] == []
    assert out["skipped"]["outdated"] == 1  # pyright: ignore[reportIndexIssue]
    kept = _run(capsys, "--include-outdated")
    row = cast(list[dict[str, object]], kept["threads"])[0]
    assert row["outdated"] is True
    assert row["path"] == ""
    assert row["line"] is None


def test_a_thread_with_no_comments_is_ignored_not_crashed_on(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(monkeypatch, threads=[_thread("T1", [])], comments=[_rest(1)])
    out = _run(capsys)
    assert out["threads"] == []
    assert out["skipped"] == {"resolved": 0, "answered": 0, "outdated": 0}


def test_both_truncation_signals_together_report_truncated_once(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(
        monkeypatch,
        threads=[_thread("T1", [_comment(1, "rev")], more=True)],
        comments=[_rest(1)],
        more=True,
    )
    assert _run(capsys)["truncated"] is True


def _install_raw(monkeypatch: pytest.MonkeyPatch, *, graphql: str, rest: str) -> None:
    monkeypatch.delenv("RESPOND_GH_HANDLE", raising=False)

    def run(cmd: list[str], **_kw: object) -> _Proc:
        if cmd[:3] == ["gh", "repo", "view"]:
            return _Proc("o/r\n")
        if cmd[:3] == ["gh", "api", "graphql"]:
            return _Proc(graphql)
        if cmd[:3] == ["gh", "api", "--paginate"]:
            return _Proc(rest)
        raise AssertionError(f"unmocked: {cmd}")

    monkeypatch.setattr(subprocess, "run", run)


@pytest.mark.parametrize("which", ["graphql", "rest"])
def test_malformed_gh_json_exits_four(
    monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    good_graphql = _graphql([])
    _install_raw(
        monkeypatch,
        graphql="{not json" if which == "graphql" else good_graphql,
        rest="[{\"id\": 1}" if which == "rest" else "[]",
    )
    with pytest.raises(fromargs.CliError) as exc:
        _ = pr_threads.pr_threads(884, handle=HANDLE)
    assert exc.value.exit_code == 4


@pytest.mark.parametrize(
    "payload",
    [
        "{}",
        "null",
        "[]",
        json.dumps({"data": {"repository": {"pullRequest": None}}}),
        json.dumps({"errors": [{"message": "boom"}], "data": None}),
    ],
)
def test_graphql_reply_without_review_threads_fails_closed(
    monkeypatch: pytest.MonkeyPatch, payload: str
) -> None:
    # An empty thread list means "nothing to answer". A reply that carries no
    # reviewThreads object must not be read as that.
    _install_raw(monkeypatch, graphql=payload, rest="[]")
    with pytest.raises(fromargs.CliError) as exc:
        _ = pr_threads.pr_threads(884, handle=HANDLE)
    assert exc.value.exit_code == 4


def test_empty_pr_with_a_valid_empty_thread_page_is_a_clean_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install_raw(monkeypatch, graphql=_graphql([]), rest="[]")
    out = _run(capsys, "--handle", HANDLE)
    assert out["unresolved_count"] == 0
    assert out["truncated"] is False


@pytest.mark.parametrize("resolved", ["true", 1, None])
def test_resolve_thread_requires_a_literal_true(
    monkeypatch: pytest.MonkeyPatch, resolved: object
) -> None:
    _ = _resolve_fake(monkeypatch, resolved)
    with pytest.raises(fromargs.CliError) as exc:
        _ = pr_threads.resolve_thread("PRRT_abc")
    assert exc.value.exit_code == 4


def test_resolve_thread_with_malformed_or_shapeless_json_exits_four(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for stdout in ("not json", "{}", "null", json.dumps({"data": {"resolveReviewThread": None}})):
        def fake_run(*_args: object, _out: str = stdout, **_kwargs: object) -> _Proc:
            return _Proc(_out)

        monkeypatch.setattr(subprocess, "run", fake_run)
        with pytest.raises(fromargs.CliError) as exc:
            _ = pr_threads.resolve_thread("PRRT_abc")
        assert exc.value.exit_code == 4


def test_resolve_thread_passes_the_id_as_a_field_not_into_the_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _resolve_fake(monkeypatch, True)
    hostile = 'X") { evil }'
    _ = pr_threads.resolve_thread(hostile)
    assert f"id={hostile}" in calls[0]
    assert all(hostile not in part for part in calls[0] if part.startswith("query="))
