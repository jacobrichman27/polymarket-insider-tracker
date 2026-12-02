"""Knowability classification lookup (override → series → question → template → model)."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from polymarket_insider_tracker.ingestor.archive.archive_vocab import (
    LABEL_SOURCE_UNKNOWN,
    REGIME_NO_PRIVATE_EDGE,
    REGIME_UNKNOWN,
    VALID_KNOWABILITY_REGIMES,
)
from polymarket_insider_tracker.ingestor.archive.decisions_client import (
    KNOWABILITY_MODEL_VERSION,
    TITLE_RULE_LABEL_SOURCE,
    DecisionsClient,
    NullDecisionsClient,
    no_edge_title_rule,
)
from polymarket_insider_tracker.ingestor.archive.knowability_templates import (
    TEMPLATE_ALLOWLIST_VERSION,
    TEMPLATE_MATCHING_ENABLED,
    match_template,
)
from polymarket_insider_tracker.storage.repos import KnowabilityRepository

KNOWABILITY_POLICY_VERSION = "knowability.v5"
VALID_REGIMES = VALID_KNOWABILITY_REGIMES
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class KnowabilityClassification:
    regime: str
    label_source: str
    template_id: str | None = None
    series_slug: str | None = None
    policy_version: str = KNOWABILITY_POLICY_VERSION
    confidence: float | None = None
    model_version: str | None = None


@dataclass(frozen=True)
class NormalizedQuestion:
    text: str
    key: str


class ModelBudget(Protocol):
    def allow(self, day_key: str) -> bool: ...

    def record_success(self) -> None: ...

    def record_error(self) -> None: ...


def normalize_question_text(question: str | None) -> NormalizedQuestion | None:
    """Exact-title key: NFKC, casefold, collapse whitespace. Empty → None."""
    if question is None:
        return None
    text = _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", question).casefold()).strip()
    if not text:
        return None
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return NormalizedQuestion(text=text, key=digest)


async def _lookup_caches(
    repo: KnowabilityRepository,
    *,
    question: str | None,
    series_slug: str | None,
    category: str | None,
    stamp: datetime,
) -> KnowabilityClassification | None:
    override = await _try_override(
        repo, series_slug=series_slug, question=question, category=category
    )
    if override is not None:
        return override
    series_hit = await _try_series(repo, series_slug)
    if series_hit is not None:
        return series_hit
    question_hit = await _try_question(repo, question)
    if question_hit is not None:
        return question_hit
    if not TEMPLATE_MATCHING_ENABLED:
        return None
    return await _try_template(repo, question=question, category=category, stamp=stamp)


async def classify_market(
    session: AsyncSession,
    *,
    question: str | None,
    series_slug: str | None,
    category: str | None = None,
    market_json: object | None = None,
    decisions: DecisionsClient | None = None,
    model_enabled: bool = False,
    budget: ModelBudget | None = None,
    now: datetime | None = None,
) -> KnowabilityClassification:
    """Lookup: override → series → question → template → title rule → optional Decisions."""
    repo = KnowabilityRepository(session)
    stamp = now if now is not None else datetime.now(UTC)
    cached = await _lookup_caches(
        repo, question=question, series_slug=series_slug, category=category, stamp=stamp
    )
    if cached is not None:
        return cached
    title_hit = await _try_title_rule(
        repo, question=question or "", series_slug=series_slug, stamp=stamp
    )
    if title_hit is not None:
        return title_hit
    if not model_enabled:
        return KnowabilityClassification(
            regime=REGIME_UNKNOWN, label_source=LABEL_SOURCE_UNKNOWN
        )
    return await _try_model(
        repo,
        decisions=decisions or NullDecisionsClient(),
        budget=budget,
        question=question or "",
        series_slug=series_slug,
        market_json=market_json,
        stamp=stamp,
    )


async def _try_title_rule(
    repo: KnowabilityRepository,
    *,
    question: str,
    series_slug: str | None,
    stamp: datetime,
) -> KnowabilityClassification | None:
    if no_edge_title_rule(question) is None:
        return None
    await _write_non_unknown_caches(
        repo,
        question=question,
        series_slug=None,  # do not paint whole series from a title cue
        regime=REGIME_NO_PRIVATE_EDGE,
        stamp=stamp,
        label_source=TITLE_RULE_LABEL_SOURCE,
    )
    return KnowabilityClassification(
        regime=REGIME_NO_PRIVATE_EDGE,
        label_source=TITLE_RULE_LABEL_SOURCE,
        series_slug=series_slug,
    )


def _override_result(
    *,
    regime: str,
    series_slug: str | None = None,
    template_id: str | None = None,
) -> KnowabilityClassification:
    return KnowabilityClassification(
        regime=regime,
        label_source="override",
        series_slug=series_slug,
        template_id=template_id,
    )


async def _series_override(
    repo: KnowabilityRepository, series_slug: str | None
) -> KnowabilityClassification | None:
    if not series_slug:
        return None
    row = await repo.latest_override(
        key_type="series",
        key_id=series_slug,
        policy_version=KNOWABILITY_POLICY_VERSION,
    )
    if row is None:
        return None
    return _override_result(regime=row.regime, series_slug=series_slug)


async def _template_override(
    repo: KnowabilityRepository,
    *,
    question: str | None,
    category: str | None,
    series_slug: str | None,
) -> KnowabilityClassification | None:
    if not question:
        return None
    match = match_template(question, category=category)
    if match is None:
        return None
    row = await repo.latest_override(
        key_type="template",
        key_id=match.template_id,
        policy_version=KNOWABILITY_POLICY_VERSION,
    )
    if row is None:
        return None
    return _override_result(
        regime=row.regime,
        series_slug=series_slug,
        template_id=match.template_id,
    )


async def _try_override(
    repo: KnowabilityRepository,
    *,
    series_slug: str | None,
    question: str | None,
    category: str | None,
) -> KnowabilityClassification | None:
    series = await _series_override(repo, series_slug)
    if series is not None:
        return series
    if not TEMPLATE_MATCHING_ENABLED:
        return None
    return await _template_override(
        repo, question=question, category=category, series_slug=series_slug
    )


async def _try_series(
    repo: KnowabilityRepository, series_slug: str | None
) -> KnowabilityClassification | None:
    if not series_slug:
        return None
    row = await repo.latest_series_cache(series_slug, KNOWABILITY_POLICY_VERSION)
    if row is None:
        return None
    return KnowabilityClassification(
        regime=row.regime,
        label_source="series",
        series_slug=series_slug,
    )


async def _try_question(
    repo: KnowabilityRepository, question: str | None
) -> KnowabilityClassification | None:
    normalized = normalize_question_text(question)
    if normalized is None:
        return None
    row = await repo.latest_question_cache(normalized.key, KNOWABILITY_POLICY_VERSION)
    if row is None:
        return None
    return KnowabilityClassification(regime=row.regime, label_source="question")


async def _try_template(
    repo: KnowabilityRepository,
    *,
    question: str | None,
    category: str | None,
    stamp: datetime,
) -> KnowabilityClassification | None:
    if not question:
        return None
    match = match_template(question, category=category)
    if match is None:
        return None
    cached = await repo.latest_template_cache(match.template_id, TEMPLATE_ALLOWLIST_VERSION)
    if cached is None:
        await repo.append_template_cache(
            template_id=match.template_id,
            allowlist_version=TEMPLATE_ALLOWLIST_VERSION,
            regime=match.regime,
            known_at=stamp,
            label_source="template",
        )
        regime = match.regime
    else:
        regime = cached.regime
    return KnowabilityClassification(
        regime=regime,
        label_source="template",
        template_id=match.template_id,
    )


async def _write_non_unknown_caches(
    repo: KnowabilityRepository,
    *,
    question: str,
    series_slug: str | None,
    regime: str,
    stamp: datetime,
    label_source: str,
) -> None:
    if regime == REGIME_UNKNOWN:
        return
    if series_slug:
        await repo.append_series_cache(
            series_slug=series_slug,
            policy_version=KNOWABILITY_POLICY_VERSION,
            regime=regime,
            known_at=stamp,
            label_source=label_source,
        )
    normalized = normalize_question_text(question)
    if normalized is None:
        return
    await repo.append_question_cache(
        question_key=normalized.key,
        question_text=normalized.text,
        policy_version=KNOWABILITY_POLICY_VERSION,
        regime=regime,
        known_at=stamp,
        label_source=label_source,
    )


async def _try_model(
    repo: KnowabilityRepository,
    *,
    decisions: DecisionsClient,
    budget: ModelBudget | None,
    question: str,
    series_slug: str | None,
    market_json: object | None,
    stamp: datetime,
) -> KnowabilityClassification:
    if budget is not None and not budget.allow(date_key(stamp)):
        return KnowabilityClassification(
            regime=REGIME_UNKNOWN, label_source=LABEL_SOURCE_UNKNOWN
        )
    result = await decisions.classify_regime(
        question=question, series_slug=series_slug, market_json=market_json
    )
    regime = result.regime if result.regime in VALID_REGIMES else REGIME_UNKNOWN
    await _write_non_unknown_caches(
        repo,
        question=question,
        series_slug=series_slug,
        regime=regime,
        stamp=stamp,
        label_source="model",
    )
    source = "model" if regime != REGIME_UNKNOWN else LABEL_SOURCE_UNKNOWN
    return KnowabilityClassification(
        regime=regime,
        label_source=source,
        series_slug=series_slug,
        confidence=result.confidence,
        model_version=KNOWABILITY_MODEL_VERSION if source == "model" else None,
    )


def date_key(stamp: datetime) -> str:
    return stamp.astimezone(UTC).date().isoformat()
