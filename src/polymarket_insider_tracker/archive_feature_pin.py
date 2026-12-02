"""Report and optionally latch the resolved archive feature_version pin.

``uv --env-file`` does not override variables already present in the process
environment. Scratch rematerialize/recompute MUST print the effective pin and
may refuse when ``--expect-feature-version`` does not match.
"""

from __future__ import annotations

import os

from polymarket_insider_tracker.archive_defaults import DEFAULT_FEATURE_VERSION

__all__ = [
    "DEFAULT_FEATURE_VERSION",
    "feature_version_source",
    "mismatch_message",
    "report_feature_version",
]


def feature_version_source() -> str:
    if "ARCHIVE_FEATURE_VERSION" in os.environ:
        return "env:ARCHIVE_FEATURE_VERSION"
    return f"default:{DEFAULT_FEATURE_VERSION}"


def report_feature_version(version: str) -> None:
    print(f"feature_version={version} source={feature_version_source()}", flush=True)


def mismatch_message(version: str, *, expect: str) -> str | None:
    if not expect or version == expect:
        return None
    return (
        f"refusing: feature_version={version!r} != --expect-feature-version={expect!r} "
        f"(source={feature_version_source()})"
    )
