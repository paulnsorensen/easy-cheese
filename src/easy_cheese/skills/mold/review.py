"""Private, submit-driven local review canvas for Mold."""
# pyright: reportAny=false, reportExplicitAny=false, reportUnusedCallResult=false, reportUnannotatedClassAttribute=false, reportDeprecated=false

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager, nullcontext
import hashlib
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path, PurePosixPath
from typing import Annotated, Union, cast

import fromargs
from typing_extensions import TypeAlias, override
from urllib.parse import parse_qs, quote, urlparse

from easy_cheese.shared.advisory_lock import advisory_lock
from easy_cheese.shared.publication import atomic_write
from easy_cheese.skills.mold import choice_step
from easy_cheese_schemas.wiring_graph import cycle_errors

JSONValue: TypeAlias = Union[
    str, int, float, bool, None, list["JSONValue"], dict[str, "JSONValue"]
]
JSONObject = dict[str, JSONValue]

MAX_BODY = 1_048_576
# A directory in a source checkout, and a ZIP member in the skill archive.
ASSET_ROOT = resources.files("easy_cheese.skills.mold") / "assets"
ASSET_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "text/javascript",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}
TAILNET_HOST_PATTERN = re.compile(r"(?:[a-z0-9-]+\.)+ts\.net")
PORT_PATTERN = re.compile(r"[0-9]{1,5}")


def _find_asset(relative: PurePosixPath) -> Traversable | None:
    """Return a bundled file, or None when it is missing or outside ASSET_ROOT."""
    if relative.is_absolute() or ".." in relative.parts:
        return None
    asset = ASSET_ROOT.joinpath(*relative.parts)
    # A source checkout can hold a symbolic link that leaves the directory.
    if (
        isinstance(ASSET_ROOT, Path)
        and isinstance(asset, Path)
        and not asset.resolve().is_relative_to(ASSET_ROOT.resolve())
    ):
        return None
    return asset if asset.is_file() else None


@contextmanager
def state_transaction(path: Path) -> Generator[None, None, None]:
    lock_path = path.with_name(f".{path.name}.lock")
    with advisory_lock(lock_path):
        yield


def _state_signature(path: Path) -> tuple[int, int] | None:
    try:
        metadata = path.stat()
    except FileNotFoundError:
        return None
    return metadata.st_mtime_ns, metadata.st_size


@dataclass(frozen=True)
class ReviewRevision:
    number: int
    document: JSONObject
    digest: str
    parent: int | None = None


@dataclass
class MoldReview:
    review_id: str
    goal: str
    revisions: list[ReviewRevision] = field(default_factory=list)
    working: dict[int, JSONObject] = field(default_factory=dict)
    generation: dict[int, int] = field(default_factory=dict)
    submissions: list[JSONObject] = field(default_factory=list)
    operations: dict[str, str] = field(default_factory=dict)
    cursor: int = 0
    closed: bool = False
    state_path: Path | None = None
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    @classmethod
    def load(cls, path: Path) -> MoldReview:
        if not path.exists():
            return cls(secrets.token_urlsafe(12), "")
        raw = json.loads(path.read_text(encoding="utf-8"))
        revisions = [ReviewRevision(**item) for item in raw.get("revisions", [])]
        working = {int(key): value for key, value in raw.get("working", {}).items()}
        generation = {int(key): value for key, value in raw.get("generation", {}).items()}
        return cls(
            raw["review_id"],
            raw.get("goal", ""),
            revisions,
            working,
            generation,
            raw.get("submissions", []),
            raw.get("operations", {}),
            raw.get("cursor", 0),
            raw.get("closed", False),
        )

    def _payload(self) -> JSONObject:
        return cast(JSONObject, {
            "review_id": self.review_id,
            "goal": self.goal,
            "revisions": [revision.__dict__ for revision in self.revisions],
            "working": {str(key): value for key, value in self.working.items()},
            "generation": {str(key): value for key, value in self.generation.items()},
            "submissions": self.submissions,
            "operations": self.operations,
            "cursor": self.cursor,
            "closed": self.closed,
        })

    def save(self, path: Path) -> None:
        with self._lock:
            atomic_write(
                path,
                json.dumps(self._payload(), sort_keys=True).encode("utf-8"),
            )

    def publish(self, document: JSONObject, base: int | None) -> ReviewRevision:
        with self._lock:
            current = self.revisions[-1].number if self.revisions else 0
            if base is not None and base != current:
                raise ValueError("stale base revision")
            blob = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
            revision = ReviewRevision(
                current + 1,
                document,
                hashlib.sha256(blob).hexdigest(),
                current or None,
            )
            self.revisions.append(revision)
            self.generation.setdefault(revision.number, 0)
            return revision


    def autosave(self, payload: JSONObject, revision: int, generation: int) -> int:
        with self._lock:
            known_revision = any(item.number == revision for item in self.revisions)
            if not known_revision or generation != self.generation.get(revision, 0):
                raise ValueError("stale working copy")
            self.working[revision] = payload
            self.generation[revision] = generation + 1
            self.save_state()
            return generation + 1

    def submit(self, payload: JSONObject, revision: int, operation_id: str) -> JSONObject:
        with self._lock:
            encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            prior = self.operations.get(operation_id)
            if prior is not None:
                if prior != encoded:
                    raise ValueError("operation ID reused with different content")
                return next(
                    item for item in self.submissions if item["operation_id"] == operation_id
                )
            if not self.revisions or revision != self.revisions[-1].number:
                raise ValueError("stale source revision")
            self.cursor += 1
            result = cast(JSONObject, {
                "submission_id": secrets.token_urlsafe(12),
                "operation_id": operation_id,
                "revision": revision,
                "feedback": payload,
                "cursor": len(self.submissions) + 1,
            })
            self.operations[operation_id] = encoded
            self.submissions.append(result)
            self.working.pop(revision, None)
            self.save_state()
            return result

    def save_state(self) -> None:
        if self.state_path is not None:
            self.save(self.state_path)


class _ReviewServer(ThreadingHTTPServer):
    review: MoldReview = cast(MoldReview, object())
    token: str = ""
    trusted_host: str | None = None
    state_signature: tuple[int, int] | None = None

    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler]) -> None:
        super().__init__(address, handler)
        self.state_lock: threading.RLock = threading.RLock()

class _Handler(BaseHTTPRequestHandler):
    @override
    def log_message(self, format: str, *args: object) -> None:
        """Do not log request paths because launch tokens can appear in URLs."""
        return

    def _review(self) -> MoldReview:
        server = cast(_ReviewServer, self.server)
        with server.state_lock:
            review = server.review
            if (
                review.state_path is not None
                and _state_signature(review.state_path) != server.state_signature
            ):
                with state_transaction(review.state_path):
                    refreshed = MoldReview.load(review.state_path)
                refreshed.state_path = review.state_path
                server.review = refreshed
                server.state_signature = _state_signature(review.state_path)
            return server.review

    def _send(
        self,
        status: int,
        body: object,
        content_type: str = "application/json",
        cookie: str | None = None,
    ) -> None:
        data = body if isinstance(body, bytes) else json.dumps(body, sort_keys=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _expected_origin(self) -> str | None:
        """Return the origin a request may come from, or None for an untrusted Host.

        Loopback requests come from ``http://127.0.0.1:<port>``. With a trusted
        tailnet host, ``tailscale serve`` forwards the original Host over TLS, so
        those requests come from ``https://<host>``. Funnel traffic is public and
        never trusted.
        """
        server = cast(_ReviewServer, self.server)
        host = self.headers.get("Host", "")
        if self.headers.get("Tailscale-Funnel-Request") is not None:
            return None
        if host == f"127.0.0.1:{server.server_port}":
            return f"http://{host}"
        name, separator, port = host.partition(":")
        if (
            server.trusted_host is not None
            and name == server.trusted_host
            and (not separator or PORT_PATTERN.fullmatch(port))
            and self.headers.get("X-Forwarded-Proto") == "https"
        ):
            return f"https://{host}"
        return None

    def _authorized(self, require_origin: bool = False) -> bool:
        expected = self._expected_origin()
        if expected is None:
            return False
        origin = self.headers.get("Origin")
        token = self.headers.get("X-Mold-Token")
        request = urlparse(self.path)
        if not token and request.path in ("/", "/index.html"):
            token = parse_qs(request.query).get("token", [""])[0]
        if not token:
            token = next(
                (
                    part[11:]
                    for part in self.headers.get("Cookie", "").split("; ")
                    if part.startswith("mold_token=")
                ),
                "",
            )
        same_origin = origin == expected if require_origin else origin in (None, "null", expected)
        return same_origin and secrets.compare_digest(token, cast(_ReviewServer, self.server).token)

    def _asset_is_authorized(self, path: str) -> bool:
        if not path.startswith("/assets/") or self._expected_origin() is None:
            return False
        if self.headers.get("Sec-Fetch-Site") == "same-origin":
            return True
        query_token = parse_qs(urlparse(self.path).query).get("token", [""])[0]
        referer_token = parse_qs(
            urlparse(self.headers.get("Referer", "")).query
        ).get("token", [""])[0]
        return secrets.compare_digest(
            query_token or referer_token, cast(_ReviewServer, self.server).token
        )

    @override
    def do_GET(self) -> None:  # pyright: ignore[reportGeneralTypeIssues]
        path = urlparse(self.path).path
        authorized = self._authorized() or self._asset_is_authorized(path)
        if not authorized:
            self._send(403, {"error": "forbidden"})
            return
        if path in ("/", "/index.html"):
            self._serve_index()
            return
        if path == "/api/review":
            self._serve_review()
            return
        if path.startswith("/assets/"):
            self._serve_asset(path)
            return
        self._send(404, {"error": "not found"})

    def _serve_index(self) -> None:
        index = ASSET_ROOT / "index.html"
        if not index.is_file():
            self._send(404, {"error": "review asset missing"})
            return
        token = cast(_ReviewServer, self.server).token
        secure = "; Secure" if (self._expected_origin() or "").startswith("https://") else ""
        self._send(
            200,
            index.read_bytes(),
            "text/html; charset=utf-8",
            f"mold_token={token}; Path=/; HttpOnly; SameSite=Strict{secure}",
        )

    def _serve_review(self) -> None:
        review = self._review()
        revision = review.revisions[-1].__dict__ if review.revisions else None
        self._send(
            200,
            {
                "review_id": review.review_id,
                "goal": review.goal,
                "revision": revision,
                "working": review.working,
                "generation": review.generation,
                "closed": review.closed,
            },
        )

    def _serve_asset(self, path: str) -> None:
        relative = PurePosixPath(path.removeprefix("/assets/"))
        asset = _find_asset(relative)
        if asset is None:
            self._send(404, {"error": "asset not found"})
            return
        content_type = ASSET_TYPES.get(relative.suffix)
        if content_type is None:
            self._send(415, {"error": "asset type not allowed"})
            return
        self._send(200, asset.read_bytes(), content_type)

    def _read_payload(self) -> JSONObject | None:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send(400, {"error": "missing Content-Length"})
            return None
        try:
            length = int(raw_length)
        except ValueError:
            self._send(400, {"error": "invalid Content-Length"})
            return None
        if length < 0:
            self._send(400, {"error": "invalid Content-Length"})
            return None
        if length > MAX_BODY:
            _ = self.rfile.read(length)
            self._send(413, {"error": "body too large"})
            return None
        try:
            payload = json.loads(self.rfile.read(length))
        except (ValueError, json.JSONDecodeError):
            self._send(400, {"error": "invalid JSON"})
            return None
        if not isinstance(payload, dict):
            self._send(400, {"error": "JSON body must be an object"})
            return None
        return cast(JSONObject, payload)

    @override
    def do_POST(self) -> None:  # pyright: ignore[reportGeneralTypeIssues]
        if not self._authorized(require_origin=True):
            self._send(403, {"error": "forbidden"})
            return
        if self.headers.get("Content-Type") != "application/json":
            self._send(415, {"error": "Content-Type must be application/json"})
            return
        payload = self._read_payload()
        if payload is None:
            return
        server = cast(_ReviewServer, self.server)
        with server.state_lock:
            state_path = server.review.state_path
            transaction = state_transaction(state_path) if state_path else nullcontext()
            with transaction:
                review = MoldReview.load(state_path) if state_path else server.review
                review.state_path = state_path
                server.review = review
                request_path = urlparse(self.path).path
                try:
                    if request_path == "/api/autosave":
                        result = self._autosave(review, payload)
                    elif request_path == "/api/submit":
                        result = self._submit(review, payload)
                    elif request_path == "/api/close":
                        result = self._close(review)
                    else:
                        self._send(404, {"error": "not found"})
                        return
                except (KeyError, TypeError, ValueError) as exc:
                    self._send(409, {"error": str(exc)})
                    return
                if request_path == "/api/close":
                    review.save_state()
                server.state_signature = _state_signature(state_path) if state_path else None
                self._send(200, result)

    @staticmethod
    def _autosave(review: MoldReview, payload: JSONObject) -> dict[str, int]:
        feedback = payload["feedback"]
        revision = int(cast(int, payload["revision"]))
        generation = int(cast(int, payload["generation"]))
        if not isinstance(feedback, dict):
            raise TypeError("feedback must be an object")
        return {"generation": review.autosave(cast(JSONObject, feedback), revision, generation)}

    @staticmethod
    def _submit(review: MoldReview, payload: JSONObject) -> JSONObject:
        feedback = payload["feedback"]
        if not isinstance(feedback, dict):
            raise TypeError("feedback must be an object")
        return review.submit(
            cast(JSONObject, feedback),
            int(cast(int, payload["revision"])),
            str(cast(str, payload["operation_id"])),
        )

    def _close(self, review: MoldReview) -> dict[str, bool]:
        review.closed = True
        return {"closed": True}


def _serve(*, state_dir: str, port: int = 0, trusted_host: str | None = None) -> None:
    """Launch the local review server and block until the review closes.

    Parameters
    ----------
    state_dir
        Directory holding review.json.
    port
        TCP port to bind; 0 picks an ephemeral port.
    trusted_host
        Tailnet name such as ``node.tailnet.ts.net`` to accept through
        ``tailscale serve``; the server still binds loopback only.
    """
    if trusted_host is not None and not TAILNET_HOST_PATTERN.fullmatch(trusted_host):
        raise fromargs.CliError(
            f"trusted host must be a lowercase *.ts.net name without a port: {trusted_host!r}",
            exit_code=2,
        )
    state = Path(state_dir)
    state.mkdir(parents=True, exist_ok=True)
    path = state / "review.json"
    with state_transaction(path):
        review = MoldReview.load(path)
        review.state_path = path
        if not path.exists() or review.closed:
            review.closed = False
            review.save(path)
    token = secrets.token_urlsafe(32)
    server = _ReviewServer(("127.0.0.1", port), _Handler)
    server.review = review
    server.token = token
    server.trusted_host = trusted_host
    server.state_signature = _state_signature(path)
    query = f"?token={quote(token, safe='')}"
    launch: JSONObject = {
        "url": f"http://127.0.0.1:{server.server_port}/{query}",
        "token": token,
        "review_id": review.review_id,
    }
    if trusted_host is not None:
        launch["remote_url"] = f"https://{trusted_host}/{query}"
        launch["tailscale_serve"] = f"tailscale serve --bg http://127.0.0.1:{server.server_port}"
    print(json.dumps(launch), flush=True)
    server.timeout = 0.2
    try:
        while True:
            server.handle_request()
            with server.state_lock:
                if server.review.closed:
                    break
                signature = _state_signature(path)
                if signature != server.state_signature:
                    with state_transaction(path):
                        refreshed = MoldReview.load(path)
                    refreshed.state_path = path
                    server.review = refreshed
                    server.state_signature = _state_signature(path)
                if server.review.closed:
                    break
    except KeyboardInterrupt:
        return None
    finally:
        server.server_close()
    return None


def serve_main(argv: list[str] | None = None) -> int:
    app = fromargs.App("review-serve", help_formatter="plain", default_command=_serve)
    return app.run(argv)


def _as_list(value: JSONValue | None) -> list[JSONValue]:
    return value if isinstance(value, list) else []


def _string_ids(value: JSONValue | None) -> list[str]:
    """Return the string ``id`` of each object in a list, in order, without repeats."""
    ids = (item.get("id") for item in _as_list(value) if isinstance(item, dict))
    return list(dict.fromkeys(item for item in ids if isinstance(item, str)))


def _dependency_warnings(document: JSONObject) -> list[str]:
    """Apply the canvas ``questionStates`` rules and name each fork that cannot unlock."""
    questions = _as_list(document.get("questions"))
    open_ids = set(_string_ids(questions))
    settled = {item for item in _as_list(document.get("settled_fork_ids")) if isinstance(item, str)}
    warnings: list[str] = []
    graph: list[tuple[str, list[str]]] = []
    for index, question in enumerate(questions):
        if not isinstance(question, dict) or "depends_on" not in question:
            continue
        question_id = question.get("id")
        label = _question_label(question, index)
        dependencies = question["depends_on"]
        if not isinstance(dependencies, list):
            warnings.append(f"{label}: depends_on is not a list of question IDs")
            continue
        for position, dependency in enumerate(dependencies):
            if not isinstance(dependency, str) or not dependency:
                warnings.append(f"{label}: depends_on[{position}] is not a non-empty string")
            elif dependency not in open_ids and dependency not in settled:
                warnings.append(
                    f"{label}: depends_on names {dependency}, which is not an open question or in settled_fork_ids"
                )
            elif dependency in open_ids and dependency in settled:
                warnings.append(
                    f"{label}: depends_on names {dependency}, which is open and also in settled_fork_ids;"
                    + f" the question waits until {dependency} leaves questions"
                )
        if isinstance(question_id, str):
            graph.append((question_id, [item for item in dependencies if isinstance(item, str)]))
    warnings.extend(
        f"depends_on cycle among open questions: {error}; these questions wait forever"
        for error in cycle_errors(graph)
    )
    return warnings


def _question_label(question: JSONObject, index: int) -> str:
    question_id = question.get("id")
    return f"question {question_id}" if isinstance(question_id, str) and question_id else f"questions[{index}]"


def _basis_warnings(document: JSONObject) -> list[str]:
    """Name each open question whose basis is missing or cites a fork that is still open."""
    warnings: list[str] = []
    questions = _as_list(document.get("questions"))
    open_ids = set(_string_ids(questions))
    decision_map = document.get("decision_map")
    if isinstance(decision_map, dict):
        open_ids.update(_string_ids(decision_map.get("open")))
    for index, question in enumerate(questions):
        if not isinstance(question, dict):
            continue
        label = _question_label(question, index)
        basis = [item for item in _as_list(question.get("basis")) if isinstance(item, dict) and _has_text(item.get("text"))]
        if not basis:
            warnings.append(f"{label}: basis is missing; lead the fork with the ledger evidence that opened it")
        for item in basis:
            ref = item.get("ref")
            if isinstance(ref, str) and ref in open_ids:
                warnings.append(f"{label}: basis cites {ref}, which is still an open fork; cite only settled forks")
    return warnings


_EARS_RESPONSE = re.compile(r"\bSHALL\b")
_PROSE_FALLBACK = "[prose-fallback]"
_DECISION_ROWS = ("decided", "agent-decided")


def _has_text(value: JSONValue | None) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _not_ears(text: JSONValue | None) -> bool:
    """Return whether a decision text lacks an EARS response and the prose marker."""
    return _has_text(text) and not _EARS_RESPONSE.search(cast(str, text)) and _PROSE_FALLBACK not in cast(str, text)


def _ears_warnings(document: JSONObject) -> list[str]:
    """Name each requirement and ledger decision that is not an EARS requirement."""
    labels: list[str] = []
    for index, requirement in enumerate(_as_list(document.get("requirements"))):
        if isinstance(requirement, dict) and _not_ears(requirement.get("text")):
            requirement_id = requirement.get("id")
            labels.append(f"requirement {requirement_id}" if isinstance(requirement_id, str) else f"requirements[{index}]")
    for row in _as_list(document.get("ledger")):
        if not isinstance(row, dict) or row.get("label") not in _DECISION_ROWS:
            continue
        row_label = f"ledger {row['label']}"
        if _not_ears(row.get("text")):
            labels.append(f"{row_label} text")
        for index, item in enumerate(_as_list(row.get("items"))):
            if isinstance(item, dict) and _not_ears(item.get("text")):
                item_id = item.get("id")
                labels.append(f"{row_label} {item_id}" if isinstance(item_id, str) else f"{row_label} items[{index}]")
    return [
        f"{label}: text is not an EARS requirement;"
        + " write [WHEN|WHILE|IF|WHERE ...] THE <system> SHALL <response>, or mark it [prose-fallback]"
        for label in labels
    ]


def _step_facts_warnings(document: JSONObject) -> list[str]:
    """Name each ledger item whose optional `step` or `facts` has the wrong shape."""
    warnings: list[str] = []
    for row in _as_list(document.get("ledger")):
        if not isinstance(row, dict):
            continue
        for index, item in enumerate(_as_list(row.get("items"))):
            if not isinstance(item, dict):
                continue
            item_id = item.get("id")
            item_name = item_id if isinstance(item_id, str) else f"items[{index}]"
            label = f"ledger {row.get('label')} {item_name}"
            step = item.get("step")
            if "step" in item and (
                isinstance(step, bool)
                or not isinstance(step, int)
                or not choice_step.LOWEST_STEP <= step <= choice_step.HIGHEST_STEP
            ):
                warnings.append(f"{label}: step must be an integer from {choice_step.LOWEST_STEP} to {choice_step.HIGHEST_STEP}")
            facts = item.get("facts")
            if "facts" in item and (
                not isinstance(facts, dict) or not all(isinstance(value, str) for value in facts.values())
            ):
                warnings.append(f"{label}: facts must be an object whose values are strings")
    return warnings


def _publish_warnings(document: JSONObject, previous: ReviewRevision | None) -> list[str]:
    """Return non-blocking warnings; publish still stores any JSON object."""
    warnings = [
        *_dependency_warnings(document),
        *_basis_warnings(document),
        *_ears_warnings(document),
        *_step_facts_warnings(document),
    ]
    if previous is not None:
        current = set(_string_ids(document.get("requirements")))
        earlier = _string_ids(previous.document.get("requirements"))
        dropped = [item for item in earlier if item not in current]
        if dropped:
            warnings.append(
                f"requirements from revision {previous.number} are missing: {', '.join(dropped)};"
                + " republish the full requirement list"
            )
    return warnings


def _publish(
    *,
    state_dir: str,
    input_path: Annotated[str, fromargs.Parameter(name="--input")],
    base_revision: int | None = None,
) -> JSONObject:
    """Publish a new revision from an input JSON document.

    The output adds ``warnings`` for fork-dependency problems, forks without a
    basis, decisions and requirements that are not EARS, ledger items with a
    malformed ``step`` or ``facts``, and dropped requirement IDs. Warnings never block the publish.

    Parameters
    ----------
    state_dir
        Directory holding review.json.
    input_path
        Path to the JSON document to publish as the next revision.
    base_revision
        Expected current revision number; a mismatch is a stale-base error.
    """
    state = Path(state_dir)
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / "review.json"
    try:
        with state_transaction(path):
            review = MoldReview.load(path)
            document = json.loads(Path(input_path).read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                raise TypeError("input JSON must be an object")
            previous = review.revisions[-1] if review.revisions else None
            revision = review.publish(cast(JSONObject, document), base_revision)
            review.save(path)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise fromargs.CliError(str(exc), exit_code=2) from exc
    warnings = _publish_warnings(revision.document, previous)
    return cast(JSONObject, {**revision.__dict__, "warnings": warnings})


def publish_main(argv: list[str] | None = None) -> int:
    app = fromargs.App("review-publish", help_formatter="plain", default_command=_publish)
    return app.run(argv)


def _poll(*, state_dir: str, after: int = 0, timeout: float = 0) -> JSONObject | None:
    """Poll for a submission past ``after``, waiting up to ``timeout`` seconds.

    Parameters
    ----------
    state_dir
        Directory holding review.json.
    after
        Submission cursor already seen by the caller.
    timeout
        Seconds to wait for a new submission before giving up.
    """
    path = Path(state_dir) / "review.json"
    deadline = time.monotonic() + timeout
    while True:
        with state_transaction(path):
            review = MoldReview.load(path)
        if len(review.submissions) > after:
            return review.submissions[after]
        if time.monotonic() >= deadline:
            print("null")
            return None
        time.sleep(0.05)


def poll_main(argv: list[str] | None = None) -> int:
    app = fromargs.App("review-poll", help_formatter="plain", default_command=_poll)
    return app.run(argv)


def _close(*, state_dir: str) -> dict[str, bool]:
    """Mark the review closed.

    Parameters
    ----------
    state_dir
        Directory holding review.json.
    """
    path = Path(state_dir) / "review.json"
    with state_transaction(path):
        review = MoldReview.load(path)
        review.closed = True
        review.save(path)
    return {"closed": True}


def close_main(argv: list[str] | None = None) -> int:
    app = fromargs.App("review-close", help_formatter="plain", default_command=_close)
    return app.run(argv)