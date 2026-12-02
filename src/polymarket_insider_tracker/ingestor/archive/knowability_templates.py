"""Knowability template allowlist slot (matching disabled by default).

Lookup order still reserves override → series → template → Decisions. When
``TEMPLATE_MATCHING_ENABLED`` is false the template step is skipped entirely.
Reserved ids are for a future allowlist bump with high-precision rules.
"""

from __future__ import annotations

from dataclasses import dataclass

from polymarket_insider_tracker.ingestor.archive.archive_vocab import (
    REGIME_NO_PRIVATE_EDGE,
    REGIME_PRIVATE_EDGE,
)

TEMPLATE_ALLOWLIST_VERSION = "knowability.templates.v1"
TEMPLATE_MATCHING_ENABLED = False

# Reserved for a future allowlist bump — matching currently disabled.
CRYPTO_UP_OR_DOWN_WINDOW = "CRYPTO_UP_OR_DOWN_WINDOW"
SPORTS_MATCHUP_WINNER = "SPORTS_MATCHUP_WINNER"
EARNINGS_BEAT_EPS = "EARNINGS_BEAT_EPS"

ALLOWLIST_REGIMES: dict[str, str] = {
    CRYPTO_UP_OR_DOWN_WINDOW: REGIME_NO_PRIVATE_EDGE,
    SPORTS_MATCHUP_WINNER: REGIME_PRIVATE_EDGE,
    EARNINGS_BEAT_EPS: REGIME_PRIVATE_EDGE,
}


@dataclass(frozen=True)
class TemplateMatch:
    template_id: str
    regime: str


def match_template(
    question: str,
    *,
    category: str | None = None,
) -> TemplateMatch | None:
    """Match question text to an allowlisted template when matching is enabled."""
    if not TEMPLATE_MATCHING_ENABLED:
        return None
    del question, category
    return None
