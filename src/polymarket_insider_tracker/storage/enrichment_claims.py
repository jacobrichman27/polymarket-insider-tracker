"""Fixed-order enrichment claims with a rotating share for each lower group."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import Select, and_, case, exists, func, select, text
from sqlalchemy.orm import aliased

from polymarket_insider_tracker.archive_defaults import DEFAULT_ENRICHMENT_STARVATION_SECONDS
from polymarket_insider_tracker.storage.models import EnrichmentWorkItemModel, TradeModel

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["CLAIM_GROUP_ORDER", "EnrichmentClaimSelector"]

# Regime upgrades are the first enrichment of a fill whose market was classified late.
CLAIM_GROUP_ORDER = (
    "insert_time",
    "regime_upgrade",
    "retry",
    "classifier_control",
    "hydrate_upgrade",
)
_INSERT = "insert_time"
_HYDRATE_UPGRADE = "hydrate_upgrade"
_NEVER = datetime.min.replace(tzinfo=UTC)


def _rank(trigger: str) -> int:
    if trigger in CLAIM_GROUP_ORDER:
        return CLAIM_GROUP_ORDER.index(trigger)
    return len(CLAIM_GROUP_ORDER)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _trade_join() -> Any:
    return and_(
        TradeModel.observation_id == EnrichmentWorkItemModel.observation_id,
        TradeModel.trade_ts == EnrichmentWorkItemModel.trade_ts,
    )


def _same_tx_running_exists() -> Any:
    """True when another running work item shares this pending row's transaction."""
    running_work = aliased(EnrichmentWorkItemModel)
    running_trade = aliased(TradeModel)
    return exists(
        select(running_work.work_id)
        .join(
            running_trade,
            and_(
                running_trade.observation_id == running_work.observation_id,
                running_trade.trade_ts == running_work.trade_ts,
            ),
        )
        .where(running_work.status == "running")
        .where(running_trade.transaction_hash == TradeModel.transaction_hash)
        .where(TradeModel.transaction_hash.is_not(None))
    )


@dataclass(frozen=True)
class _Group:
    trigger: str
    oldest: datetime
    last_start: datetime
    eligible: bool


def _least_served(groups: list[_Group]) -> _Group:
    return min(groups, key=lambda group: (group.last_start, _rank(group.trigger), group.trigger))


def _due_groups(
    top: _Group, lower: list[_Group], *, starts: dict[str, datetime], now: datetime
) -> list[_Group]:
    """Overdue lower groups when no lower group has started inside the share window."""
    cutoff = _utc(now) - timedelta(seconds=DEFAULT_ENRICHMENT_STARVATION_SECONDS)
    if not _share_window_open(top, starts, cutoff):
        return []
    return [group for group in lower if group.oldest <= cutoff]


def _share_window_open(top: _Group, starts: dict[str, datetime], cutoff: datetime) -> bool:
    if top.trigger != _INSERT and top.last_start < cutoff:
        return False
    lowest_recent = max(
        (_rank(trigger) for trigger, started in starts.items() if started >= cutoff),
        default=-1,
    )
    return lowest_recent <= _rank(top.trigger)


class EnrichmentClaimSelector:
    """Choose the next pending enrichment work item."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def next_candidate(
        self, *, now: datetime, concurrency: int, skipped: frozenset[int]
    ) -> EnrichmentWorkItemModel | None:
        if self.session.get_bind().dialect.name == "postgresql":
            # JIT compilation across tape partitions costs more than these short queries.
            await self.session.execute(text("SET LOCAL jit = off"))
        starts = await self._recent_starts(now)
        groups = await self._pending_groups(starts=starts, skipped=skipped)
        for _ in range(len(groups)):
            chosen = await self._choose_group(
                groups, starts=starts, now=now, concurrency=concurrency
            )
            candidate = await self._oldest_in_group(chosen.trigger, skipped=skipped)
            if candidate is not None:
                return candidate
            groups.remove(chosen)
        return None

    async def hydrate_upgrade_slot_free(self, work: EnrichmentWorkItemModel) -> bool:
        """Allow at most one running hydrate upgrade."""
        if work.trigger != _HYDRATE_UPGRADE:
            return True
        if self.session.get_bind().dialect.name == "postgresql":
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:slot))"),
                {"slot": "enrichment-hydrate-upgrade-slot"},
            )
        return not await self._hydrate_upgrade_running()

    async def _hydrate_upgrade_running(self) -> bool:
        result = await self.session.execute(
            select(EnrichmentWorkItemModel.work_id)
            .where(EnrichmentWorkItemModel.status == "running")
            .where(EnrichmentWorkItemModel.trigger == _HYDRATE_UPGRADE)
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    def _claimable(self, stmt: Select[Any], skipped: frozenset[int]) -> Select[Any]:
        stmt = (
            stmt.outerjoin(TradeModel, _trade_join())
            .where(EnrichmentWorkItemModel.status == "pending")
            .where(~_same_tx_running_exists())
        )
        if skipped:
            stmt = stmt.where(EnrichmentWorkItemModel.work_id.not_in(skipped))
        return stmt

    async def _pending_groups(
        self, *, starts: dict[str, datetime], skipped: frozenset[int]
    ) -> list[_Group]:
        stmt = self._claimable(
            select(
                EnrichmentWorkItemModel.trigger,
                func.min(EnrichmentWorkItemModel.enqueued_at),
                func.sum(case((TradeModel.featuring_reason == "eligible", 1), else_=0)),
            ),
            skipped,
        ).group_by(EnrichmentWorkItemModel.trigger)
        rows = (await self.session.execute(stmt)).all()
        if not rows:
            return []
        blocked = await self._hydrate_upgrade_running()
        groups = [
            _Group(str(trigger), _utc(oldest), starts.get(str(trigger), _NEVER), bool(eligible))
            for trigger, oldest, eligible in rows
            if not (blocked and trigger == _HYDRATE_UPGRADE)
        ]
        return sorted(groups, key=lambda group: (_rank(group.trigger), group.trigger))

    async def _recent_starts(self, now: datetime) -> dict[str, datetime]:
        # Remember several windows so the share rotates across groups.
        memory = DEFAULT_ENRICHMENT_STARVATION_SECONDS * len(CLAIM_GROUP_ORDER)
        cutoff = now - timedelta(seconds=memory)
        result = await self.session.execute(
            select(EnrichmentWorkItemModel.trigger, func.max(EnrichmentWorkItemModel.started_at))
            .where(EnrichmentWorkItemModel.started_at >= cutoff)
            .group_by(EnrichmentWorkItemModel.trigger)
        )
        return {str(trigger): _utc(started) for trigger, started in result.all()}

    async def _choose_group(
        self,
        groups: list[_Group],
        *,
        starts: dict[str, datetime],
        now: datetime,
        concurrency: int,
    ) -> _Group:
        top, lower = groups[0], groups[1:]
        if not lower:
            return top
        if top.trigger == _INSERT and top.eligible and await self._reserved_share(concurrency):
            return _least_served(lower)
        due = _due_groups(top, lower, starts=starts, now=now)
        return _least_served(due) if due else top

    async def _reserved_share(self, concurrency: int) -> bool:
        if concurrency < 2:
            return False
        return await self._running_eligible_inserts() >= concurrency - 1

    async def _running_eligible_inserts(self) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(EnrichmentWorkItemModel)
            .join(TradeModel, _trade_join())
            .where(EnrichmentWorkItemModel.status == "running")
            .where(EnrichmentWorkItemModel.trigger == _INSERT)
            .where(TradeModel.featuring_reason == "eligible")
        )
        return int(result.scalar_one())

    async def _oldest_in_group(
        self, trigger: str, *, skipped: frozenset[int]
    ) -> EnrichmentWorkItemModel | None:
        eligible_rank = case((TradeModel.featuring_reason == "eligible", 0), else_=1)
        order: tuple[Any, ...] = (EnrichmentWorkItemModel.enqueued_at.asc(),)
        if trigger == _INSERT:
            order = (eligible_rank.asc(), *order)
        stmt = (
            self._claimable(select(EnrichmentWorkItemModel), skipped)
            .where(EnrichmentWorkItemModel.trigger == trigger)
            .order_by(*order, EnrichmentWorkItemModel.work_id.asc())
            .limit(1)
        )
        if self.session.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update(of=EnrichmentWorkItemModel, skip_locked=True)
        result = await self.session.execute(stmt)
        value = result.scalar_one_or_none()
        return value if isinstance(value, EnrichmentWorkItemModel) else None
