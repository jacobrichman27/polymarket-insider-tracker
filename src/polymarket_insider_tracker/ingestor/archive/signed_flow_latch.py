"""Explicit Useful λ publish latch keyed by feature_version."""

from __future__ import annotations

__all__ = ["signed_flow_latch_published"]


def signed_flow_latch_published(
    *,
    active_feature_version: str,
    latched_feature_version: str,
) -> bool:
    """True only when the operator latch names the active feature_version."""
    latched = latched_feature_version.strip()
    if not latched:
        return False
    return latched == active_feature_version.strip()
