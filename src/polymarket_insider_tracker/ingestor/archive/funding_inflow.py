"""Classify inbound collateral transfers as external deposits or protocol inflows."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import cast

from eth_typing import HexStr

from polymarket_insider_tracker.ingestor.archive.funding_log_provider import (
    LogChunk,
    LogProviderGuard,
    address_topic,
    fetch_event_chunk,
    fetch_receipt_logs,
)
from polymarket_insider_tracker.ingestor.archive.funding_route import (
    ROUTE_DIRECT,
    ROUTE_ROUTER_OR_DEPOSIT,
)
from polymarket_insider_tracker.ingestor.archive.receipt_decode import (
    ORDER_FILLED_V2_TOPIC0,
    V2_EXCHANGE_TAKERS,
)
from polymarket_insider_tracker.profiler._funding_rpc import (
    TRANSFER_EVENT_TOPIC,
    USDC_BRIDGED,
    USDC_NATIVE,
    TransferLogHost,
)

__all__ = [
    "COLLATERAL_TOKENS",
    "InboundTransfer",
    "InflowClassifier",
    "POLYMARKET_PROTOCOL_CONTRACTS",
    "PUSD",
    "PUSD_ONRAMP",
    "PUSD_WRAPPED_TOPIC",
    "is_external_inbound",
]

PUSD = "0xc011a7e12a19f7b1f670d46f03b03f3342e82dfb"
PUSD_ONRAMP = "0x93070a847efef7f70739046a929d47a521f5b8ee"
# Wrapped(address caller, address asset, address to, uint256 amount)
PUSD_WRAPPED_TOPIC = "0xc00a5c84859ae82a7f5e6a2773283fb525335d5b3195f61174aa1ecc7e15dd84"
COLLATERAL_TOKENS = (USDC_BRIDGED, USDC_NATIVE, PUSD)

_USDC = frozenset({USDC_BRIDGED.lower(), USDC_NATIVE.lower()})
_COLLATERAL = _USDC | {PUSD}
_ZERO_ADDRESS = "0x" + "0" * 40
_MIN_INFLOW_USDC = Decimal(1)
_BATCH_PAYOUT_RECIPIENTS = 20
_EXCHANGES = tuple(sorted(V2_EXCHANGE_TAKERS))

# Polymarket contracts and distributors whose outbound collateral is a payout,
# redemption, reward, or internal withdrawal rather than external funding.
POLYMARKET_PROTOCOL_CONTRACTS: frozenset[str] = frozenset(
    {
        "0x4d97dcd97ec945f40cf65f87097ace5ea0476045",  # ConditionalTokens (CTF)
        "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e",  # CTFExchange
        "0xc5d563a36ae78145c45a50134d48a1215220f80a",  # NegRiskCTFExchange
        "0xd91e80cf2e7be2e162c6513ced06f1dd0da35296",  # NegRiskAdapter
        "0xc417fd8e9661c0d2120b64a04bb3278c17e99db1",  # Polymarket settlement proxy
        *V2_EXCHANGE_TAKERS,
        "0x006f54f7f9a22e0000cc2ab60031000000ae9fef",  # Protocol V2 position token
        "0xa1200000d0002264c9a1698e001292d00e1b00af",  # Batched redemption payouts
        "0xdca4af75705dbb50f62437045aff9921947917d2",  # Perps deposit contract
        "0xada100db00ca00073811820692005400218fce1f",  # Collateral adapter
        "0xada100874d00e3331d00f2007a9c336a65009718",  # Collateral adapter
        "0xada2005600dec949baf300f4c6120000bdb6eaab",  # Collateral adapter
        "0xada200001000ef00d07553cee7006808f895c6f1",  # Collateral adapter
        "0xc288480574783bd7615170660d71753378159c47",  # Liquidity rewards
        "0x2c2795ea295d5eb51f9121b728ed2ea4e936a709",  # Liquidity rewards
        "0xd7a0535cd4349145ac47693803988d59c015d4ba",  # Liquidity rewards
        "0xacec560fe65386b66afb95ec3e0c6e559c7e0582",  # Liquidity rewards
        "0xf7cd89be08af4d4d6b1522852ced49fc10169f64",  # Sponsored rewards
        "0xdd8db71ce3be8d71ff148b2163d64da181a29e8b",  # Sponsored rewards
        "0x3a9418b2651c8164db5ebc56f12008137865e0f7",  # Maker rebates
        "0xfdb1b8dc7f5789a0c9a398026585b8b10fba5507",  # Maker rebates
        "0x520bf77d9d34c34a6a9723f50e1dcb887ed238c5",  # Taker rebates
        "0xc536633ff12ee52e280b2af2594031060c5aaf41",  # Holding rewards
        "0x607c8c9866ef3b4665c5a384188706be738d8bf8",  # Holding rewards
        "0x1510565e93c9729410b6e41088e014e312fd8829",  # Referral rewards
        "0x8a80356b6304a08c24da30b0cf0d85b6907824ee",  # Referral rewards
    }
)

# Shared bridge and deposit services seen funding Polymarket wallets.
_DEPOSIT_SERVICES = frozenset(
    {
        "0xf70da97812cb96acdf810712aa562db8dfa3dbef",  # Relay solver
        "0xb92fe925dc43a0ecde6c8b1a2709c170ec4fff4f",  # Relay router
        "0xccc88a9d1b4ed6b0eaba998850414b24f1c315be",  # Relay approval proxy
        "0xc8a6871d4ec4dae64f605db0f8a0b3d9ef928d64",  # Relay-fed deposit contract
        "0x836b336fca26913176efc45a5a6e5e72cd7bd13b",  # Stablecoin deposit service
        "0x0729e2a4716d9f7dd17858d5d504426d228697f7",  # Relay-fed deposit service
    }
)


@dataclass(frozen=True)
class InboundTransfer:
    funder: str
    amount_usdc: Decimal
    block_number: int
    tx_hash: str
    token: str
    block_timestamp: int | None = None
    protocol: bool = False
    route: str | None = None


def is_external_inbound(row: InboundTransfer, *, max_block: int | None) -> bool:
    if row.protocol or row.funder.lower() in POLYMARKET_PROTOCOL_CONTRACTS:
        return False
    return max_block is None or row.block_number <= max_block


def _protocol(row: InboundTransfer, funder: str) -> InboundTransfer:
    return replace(row, funder=funder, protocol=True, route=None)


def _is_pusd_mint(row: InboundTransfer) -> bool:
    return row.token.lower() == PUSD and row.funder == _ZERO_ADDRESS


@dataclass(frozen=True)
class _Log:
    emitter: str
    topics: tuple[str, ...]

    def address(self, index: int) -> str:
        return "0x" + self.topics[index][-40:]

    def is_event(self, topic: str, count: int) -> bool:
        return len(self.topics) == count and self.topics[0] == topic


def _hex(raw: object) -> str:
    if isinstance(raw, bytes):
        return "0x" + raw.hex()
    return str(raw).lower()


def _log(entry: Mapping[str, object]) -> _Log:
    topics = entry.get("topics")
    items = cast(Sequence[object], topics) if isinstance(topics, list | tuple) else ()
    return _Log(str(entry.get("address", "")).lower(), tuple(_hex(item) for item in items))


def _tx_emitters(logs: Sequence[Mapping[str, object]]) -> dict[str, str]:
    return {
        _hex(entry.get("transactionHash")): str(entry.get("address", "")).lower() for entry in logs
    }


class _Receipt:
    """The logs of one candidate deposit transaction."""

    def __init__(self, entries: Sequence[Mapping[str, object]]) -> None:
        self._logs = [_log(entry) for entry in entries]
        self._transfers = [
            log
            for log in self._logs
            if log.emitter in _COLLATERAL and log.is_event(TRANSFER_EVENT_TOPIC, 3)
        ]

    def classify(self, row: InboundTransfer, wallet: str) -> InboundTransfer:
        emitter = self._protocol_emitter()
        if emitter is not None:
            return _protocol(row, emitter)
        if _is_pusd_mint(row):
            return self._wrapped(row, wallet)
        if self._recipients(row.funder) >= _BATCH_PAYOUT_RECIPIENTS:
            return _protocol(row, row.funder)
        return replace(row, route=self.route(row.funder))

    def pays(self, wallet: str) -> bool:
        return any(log.address(2) == wallet for log in self._transfers)

    def route(self, funder: str) -> str:
        if funder in _DEPOSIT_SERVICES or funder in self.wrap_recipients():
            return ROUTE_ROUTER_OR_DEPOSIT
        return ROUTE_DIRECT

    def _protocol_emitter(self) -> str | None:
        for log in self._logs:
            if log.emitter in POLYMARKET_PROTOCOL_CONTRACTS:
                return log.emitter
        return None

    def _recipients(self, sender: str) -> int:
        return len({log.address(2) for log in self._transfers if log.address(1) == sender})

    def wrap_recipients(self) -> set[str]:
        return {
            log.address(3)
            for log in self._logs
            if log.emitter == PUSD and log.is_event(PUSD_WRAPPED_TOPIC, 4)
        }

    def _wrapped(self, row: InboundTransfer, wallet: str) -> InboundTransfer:
        source = self._wrap_source(wallet)
        if source is None:
            return _protocol(row, PUSD_ONRAMP)
        return replace(row, funder=source, route=ROUTE_ROUTER_OR_DEPOSIT)

    def _wrap_source(self, wallet: str) -> str | None:
        """The address whose USDC entered pUSD just before this wallet's mint."""
        source: str | None = None
        for log in self._transfers:
            if _mints_to(log, wallet):
                return source
            source = _usdc_into_pusd(log) or source
        return None


def _mints_to(log: _Log, wallet: str) -> bool:
    return log.emitter == PUSD and log.address(1) == _ZERO_ADDRESS and log.address(2) == wallet


def _usdc_into_pusd(log: _Log) -> str | None:
    if log.emitter in _USDC and log.address(2) == PUSD:
        return log.address(1)
    return None


class InflowClassifier:
    """Sort one wallet's collateral inflows, reading each transaction at most once."""

    def __init__(
        self,
        host: TransferLogHost,
        guard: LogProviderGuard,
        *,
        wallet: str,
        charge: Callable[[], bool],
    ) -> None:
        self._host = host
        self._guard = guard
        self._wallet = wallet.lower()
        self._charge = charge
        self._receipts: dict[str, _Receipt] = {}
        self.failure: LogChunk | None = None

    async def prefilter(self, rows: list[InboundTransfer]) -> list[InboundTransfer] | None:
        """Drop dust and mark mints and trade settlements that cannot be deposits."""
        kept = [row for row in rows if row.amount_usdc >= _MIN_INFLOW_USDC]
        kept_or_none = await self._mark_mints(kept)
        if kept_or_none is None:
            return None
        return await self._mark_trades(kept_or_none)

    async def _mark_mints(self, rows: list[InboundTransfer]) -> list[InboundTransfer] | None:
        mints = [row.block_number for row in rows if _is_pusd_mint(row)]
        if not mints:
            return rows
        wraps = await self._events(
            (PUSD,),
            [
                HexStr(PUSD_WRAPPED_TOPIC),
                address_topic(PUSD_ONRAMP),
                None,
                address_topic(self._wallet),
            ],
            (min(mints), max(mints)),
        )
        if wraps is None:
            return None
        return [_mark_unwrapped_mint(row, wraps) for row in rows]

    async def _mark_trades(self, rows: list[InboundTransfer]) -> list[InboundTransfer] | None:
        candidates = [row.block_number for row in rows if _may_be_trade(row)]
        if not candidates:
            return rows
        fills = await self._events(
            _EXCHANGES,
            [HexStr(ORDER_FILLED_V2_TOPIC0), None, address_topic(self._wallet)],
            (min(candidates), max(candidates)),
        )
        if fills is None:
            return None
        return [_mark_trade(row, fills) for row in rows]

    async def classify_until_deposit(
        self, rows: list[InboundTransfer], *, newest_first: bool
    ) -> list[InboundTransfer] | None:
        """Classify candidates in walk order up to the first external deposit."""
        ordered = sorted(
            rows, key=lambda row: (row.block_number, row.tx_hash), reverse=newest_first
        )
        for index, row in enumerate(ordered):
            classified = await self._classify_candidate(row)
            if classified is None:
                return None
            ordered[index] = classified
            if is_external_inbound(classified, max_block=None):
                break
        return ordered

    async def _classify_candidate(self, row: InboundTransfer) -> InboundTransfer | None:
        if not is_external_inbound(row, max_block=None):
            return row
        return await self._classify(row)

    async def _classify(self, row: InboundTransfer) -> InboundTransfer | None:
        receipt = await self._receipt(row.tx_hash)
        if receipt is None:
            return None
        if not receipt.pays(self._wallet):
            self.failure = LogChunk([], row.block_number, failure="receipt_unreadable")
            return None
        return receipt.classify(row, self._wallet)

    async def route_of(self, tx_hash: str, funder: str, charge: Callable[[], bool]) -> str | None:
        self._charge = charge
        receipt = await self._receipt(tx_hash)
        if receipt is None:
            return None
        if self._wallet in receipt.wrap_recipients():
            return ROUTE_ROUTER_OR_DEPOSIT
        return receipt.route(funder.lower())

    async def _receipt(self, tx_hash: str) -> _Receipt | None:
        cached = self._receipts.get(tx_hash)
        if cached is not None:
            return cached
        chunk = await fetch_receipt_logs(
            self._host, self._guard, tx_hash=tx_hash, charge=self._charge
        )
        if not self._usable(chunk):
            return None
        receipt = _Receipt(chunk.logs)
        self._receipts[tx_hash] = receipt
        return receipt

    async def _events(
        self,
        addresses: Sequence[str],
        topics: list[HexStr | None],
        bounds: tuple[int, int],
    ) -> dict[str, str] | None:
        chunk = await fetch_event_chunk(
            self._host,
            self._guard,
            addresses=addresses,
            topics=topics,
            from_block=bounds[0],
            to_block=bounds[1],
            charge=self._charge,
        )
        return _tx_emitters(chunk.logs) if self._usable(chunk) else None

    def _usable(self, chunk: LogChunk) -> bool:
        if chunk.pruned or chunk.failure is not None:
            self.failure = chunk
            return False
        return True


def _may_be_trade(row: InboundTransfer) -> bool:
    return is_external_inbound(row, max_block=None) and not _is_pusd_mint(row)


def _mark_unwrapped_mint(row: InboundTransfer, wraps: Mapping[str, str]) -> InboundTransfer:
    if _is_pusd_mint(row) and row.tx_hash not in wraps:
        return _protocol(row, PUSD)
    return row


def _mark_trade(row: InboundTransfer, fills: Mapping[str, str]) -> InboundTransfer:
    exchange = fills.get(row.tx_hash)
    if exchange is None or not _may_be_trade(row):
        return row
    return _protocol(row, exchange)
