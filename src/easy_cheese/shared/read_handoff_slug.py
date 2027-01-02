"""Read the handoff preamble from a .cheese/<phase>/<slug>.md artifact.

Emits JSON with keys: status, next, artifact, orientation, halt_reason,
taste_test, durable_flags, baseline.

    python3 shared/scripts/read_handoff_slug.py --phase age --slug foo
    -> {"status": "ok", "next": "cure", ...}
"""
from __future__ import annotations

from pathlib import Path

import fromargs

from easy_cheese.shared import handoff, paths
from easy_cheese.shared.wheypoint import canonical, resolve


def read_handoff_slug(
    *, phase: str, slug: str, corpus_root: str | None = None
) -> dict[str, object]:
    """Read the handoff preamble from a .cheese/<phase>/<slug>.md artifact.

    Parameters
    ----------
    phase
        Pipeline phase directory name.
    slug
        Artifact slug.
    corpus_root
        The corpus used at phase entry; defaults to this project's XDG corpus.
    """
    if phase not in paths.PHASES:
        raise fromargs.CliError(
            f"unknown phase {phase!r}; expected one of {sorted(paths.PHASES)}"
        )
    artifact = paths.artifact_path(phase, slug)
    try:
        text = (
            artifact.read_text(encoding="utf-8")
            if artifact.is_file()
            else _recovered_text(artifact, slug, corpus_root=corpus_root)
        )
        parsed = handoff.parse_handoff_slug(text)
    except OSError as exc:
        raise fromargs.CliError(f"cannot read artifact {artifact}: {exc}") from exc
    except handoff.HandoffParseError as exc:
        raise fromargs.CliError(f"malformed handoff preamble in {artifact}: {exc}") from exc
    return handoff.slug_payload(parsed)


def _recovered_text(artifact: Path, slug: str, *, corpus_root: str | None) -> str:
    """Read only the verified phase pin, not an arbitrary sibling's handoff."""
    if not artifact.is_absolute():
        ref = f"repo:{artifact.as_posix()}"
        for item in resolve.resolve(slug, corpus_root=corpus_root).recovered_artifacts:
            if item.ref != ref or item.location is None:
                continue
            data = item.location.read_bytes()
            if canonical.digest_bytes(data) != item.digest:
                raise fromargs.CliError(f"artifact changed: {item.location}")
            return data.decode("utf-8")
    raise fromargs.CliError(f"artifact not found: {artifact}")


def build_app() -> fromargs.App:
    return fromargs.App(
        "read-handoff-slug",
        help="Read the handoff preamble from a .cheese/<phase>/<slug>.md artifact.",
        help_formatter="plain",
        default_command=read_handoff_slug,
    )


def main(argv: list[str] | None = None) -> int:
    return build_app().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())