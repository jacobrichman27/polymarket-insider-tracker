"""Closed-vocabulary OrderFilled / CTF receipt decode for the receipt arm."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, cast

from eth_abi.abi import decode as abi_decode

from polymarket_insider_tracker.ingestor.archive.json_payload import json_object
from polymarket_insider_tracker.storage.models import TradeModel

__all__ = [
    "ONCHAIN_DIRECTIONS",
    "ORDER_FILLED_TOPIC0",
    "ORDER_FILLED_V2_TOPIC0",
    "V2_EXCHANGE_TAKERS",
    "CachingReceiptFetcher",
    "DecodedFill",
    "ReceiptFetcher",
    "apply_decoded_fill",
    "build_http_receipt_fetcher",
    "caching_receipt_fetcher",
    "decode_receipt_for_trade",
    "failed_decoded_fill",
    "normalize_receipt",
]

# Closed vocabulary for trades.onchain_direction (A-001 / T059).
ONCHAIN_DIRECTIONS = frozenset({"buy", "sell", "mint", "merge", "unknown"})

# keccak topic0 for Polymarket CTF Exchange OrderFilled + CTF split/merge.
# V1 (retired Apr 2026): maker/taker asset ids. V2 (live): explicit Side + tokenId.
ORDER_FILLED_TOPIC0 = "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6"
ORDER_FILLED_V2_TOPIC0 = "0xd543adfd945773f1a62f74f0ee55a5e3b9b1a28262980ba90b1a89f2ea84d8ee"
POSITION_SPLIT_TOPIC0 = "0x2e6bb91f8cbcda0c93623c54d0403a43514fabc40084ec96b6d5379a74786298"
POSITIONS_MERGE_TOPIC0 = "0x6f13ca62553fcc2bcd2372180a43949c1e4cebba603901ede2f4e14f36b282ca"
# V2 taker-order OrderFilled sets taker to the exchange, not the counterparty.
V2_EXCHANGE_TAKERS = frozenset(
    {
        "0xe111180000d2663c0091e4f400237545b87b996b",
        "0xe2222d279d744050d28e00520010520000310f59",
        "0xe3333700ca9d93003f00f0f71f8515005f6c00aa",
    }
)

_COLLATERAL_ASSET_ID = 0
_FEE_SCALE = Decimal(1_000_000)
_ORDER_FILLED_V1_DATA = ("uint256", "uint256", "uint256", "uint256", "uint256")
_ORDER_FILLED_V2_DATA = (
    "uint8",
    "uint256",
    "uint256",
    "uint256",
    "uint256",
    "bytes32",
    "bytes32",
)
_SIDE_BUY = 0
_SIDE_SELL = 1

ReceiptFetcher = Callable[[str], Awaitable[Mapping[str, object] | None]]


def _empty_receipt_cache() -> dict[str, Mapping[str, object] | None]:
    return {}


@dataclass(frozen=True)
class DecodedFill:
    """One trade's receipt decode result."""

    status: str
    onchain_direction: str | None
    block_number: int | None
    log_index: int | None
    fee_usdc: Decimal | None
    counterparty_wallets: tuple[str, ...]
    maker: str | None
    taker: str | None


def normalize_receipt(raw: Mapping[str, Any]) -> dict[str, object]:
    """Turn a web3 AttributeDict (or plain mapping) into plain JSON-ish dicts."""
    logs_raw = raw.get("logs") or ()
    logs = [_normalize_log(entry) for entry in logs_raw]
    return {
        "blockNumber": raw.get("blockNumber"),
        "transactionHash": raw.get("transactionHash"),
        "logs": logs,
    }


def decode_receipt_for_trade(
    receipt: Mapping[str, object],
    *,
    proxy_wallet: str,
    token_id: str,
) -> DecodedFill:
    """Match OrderFilled (else CTF split/merge) for this wallet/token."""
    wallet = proxy_wallet.lower()
    token = _parse_token_id(token_id)
    if token is None:
        return _failed()
    block = _optional_int(receipt.get("blockNumber"))
    v2_fill = _decode_v2_for_trade(receipt, wallet=wallet, token=token, block=block)
    if v2_fill is not None:
        return v2_fill
    fills = _order_filled_matches(receipt, wallet=wallet, token=token, block=block)
    if len(fills) == 1:
        return fills[0]
    if len(fills) > 1:
        return _partial_ambiguous(fills[0])
    return _mint_merge_or_failed(receipt, wallet=wallet, block=block)


def failed_decoded_fill(*, block_number: int | None = None) -> DecodedFill:
    """Return a failed decode that clears locators and role fields."""
    return _failed(block_number=block_number)


def apply_decoded_fill(trade: TradeModel, fill: DecodedFill) -> str:
    """Write decode fields onto the trade row; return receipt_status."""
    trade.receipt_status = fill.status
    trade.onchain_direction = fill.onchain_direction
    trade.block_number = fill.block_number
    trade.log_index = fill.log_index
    trade.fee_usdc = fill.fee_usdc
    trade.counterparty_wallets = list(fill.counterparty_wallets) or None
    trade.maker_wallet = fill.maker
    trade.taker_wallet = fill.taker
    return fill.status


@dataclass
class CachingReceiptFetcher:
    """FR-017: one RPC per tx; callers still decode per observation/wallet."""

    _inner: ReceiptFetcher
    _cache: dict[str, Mapping[str, object] | None] = field(default_factory=_empty_receipt_cache)
    rpc_fetches: int = 0

    def has(self, tx_hash: str) -> bool:
        return tx_hash.lower() in self._cache

    async def __call__(self, tx_hash: str) -> Mapping[str, object] | None:
        key = tx_hash.lower()
        if key not in self._cache:
            self.rpc_fetches += 1
            self._cache[key] = await self._inner(tx_hash)
        return self._cache[key]

    async def aclose(self) -> None:
        close = getattr(self._inner, "aclose", None)
        if not callable(close):
            return
        result = close()
        if inspect.isawaitable(result):
            await result


def caching_receipt_fetcher(inner: ReceiptFetcher) -> CachingReceiptFetcher:
    return CachingReceiptFetcher(_inner=inner)


class _HttpReceiptFetch:
    """Per-process receipt fetch over one AsyncHTTPProvider."""

    def __init__(self, rpc_url: str) -> None:
        from web3 import AsyncWeb3

        self._w3 = AsyncWeb3(AsyncWeb3.AsyncHTTPProvider(rpc_url))

    async def __call__(self, tx_hash: str) -> Mapping[str, object] | None:
        from eth_typing import HexStr

        try:
            raw = await self._w3.eth.get_transaction_receipt(HexStr(tx_hash))
        except Exception:
            return None
        return normalize_receipt(dict(raw))

    async def aclose(self) -> None:
        from polymarket_insider_tracker.profiler.rpc_close import disconnect_web3

        await disconnect_web3(self._w3)


def build_http_receipt_fetcher(rpc_url: str) -> CachingReceiptFetcher:
    """Lazy AsyncWeb3 eth_getTransactionReceipt fetcher with per-process tx cache."""
    return caching_receipt_fetcher(_HttpReceiptFetch(rpc_url))


def _normalize_log(entry: Mapping[str, Any]) -> dict[str, object]:
    topics = entry.get("topics") or ()
    return {
        "topics": [_as_hex(topic) for topic in topics],
        "data": _as_hex(entry.get("data") or "0x"),
        "logIndex": entry.get("logIndex"),
        "blockNumber": entry.get("blockNumber"),
        "address": _as_hex(entry.get("address") or "0x"),
    }


def _order_filled_matches(
    receipt: Mapping[str, object],
    *,
    wallet: str,
    token: int,
    block: int | None,
) -> list[DecodedFill]:
    matched: list[DecodedFill] = []
    for log in _logs(receipt):
        fill = _try_order_filled(log, wallet=wallet, token=token, block=block)
        if fill is not None:
            matched.append(fill)
    return matched


def _try_order_filled(
    log: Mapping[str, object],
    *,
    wallet: str,
    token: int,
    block: int | None,
) -> DecodedFill | None:
    topic = _topic0(log)
    if topic == ORDER_FILLED_TOPIC0:
        return _try_order_filled_v1(log, wallet=wallet, token=token, block=block)
    return None


@dataclass(frozen=True)
class _V2Event:
    maker: str
    taker: str
    token: int
    side: int
    fee: int
    log_index: int | None
    block_number: int | None
    taker_order: bool


def _decode_v2_for_trade(
    receipt: Mapping[str, object],
    *,
    wallet: str,
    token: int,
    block: int | None,
) -> DecodedFill | None:
    events = _v2_events_for_wallet(receipt, wallet=wallet, block=block)
    maker_fills = _maker_order_fills(events, wallet=wallet, token=token)
    if maker_fills:
        return _resolve_maker_observation(maker_fills, wallet=wallet)
    return _resolve_taker_observation(events, wallet=wallet, token=token)


def _v2_events_for_wallet(
    receipt: Mapping[str, object],
    *,
    wallet: str,
    block: int | None,
) -> list[_V2Event]:
    events: list[_V2Event] = []
    for log in _logs(receipt):
        event = _parse_v2_event(log, block=block)
        if event is None or wallet not in {event.maker, event.taker}:
            continue
        events.append(event)
    return events


def _parse_v2_event(log: Mapping[str, object], *, block: int | None) -> _V2Event | None:
    if _topic0(log) != ORDER_FILLED_V2_TOPIC0:
        return None
    topics = _maker_taker_topics(log)
    decoded = _decode_v2_data(str(log.get("data") or "0x"))
    if topics is None or decoded is None:
        return None
    maker, taker = topics
    side, fill_token, _maker_amt, _taker_amt, fee = decoded
    return _V2Event(
        maker=maker,
        taker=taker,
        token=fill_token,
        side=side,
        fee=fee,
        log_index=_optional_int(log.get("logIndex")),
        block_number=_optional_int(log.get("blockNumber")) or block,
        taker_order=taker in V2_EXCHANGE_TAKERS,
    )


def _maker_order_fills(
    events: Sequence[_V2Event],
    *,
    wallet: str,
    token: int,
) -> list[_V2Event]:
    return [
        event
        for event in events
        if not event.taker_order and event.maker == wallet and event.token == token
    ]


def _resolve_maker_observation(fills: Sequence[_V2Event], *, wallet: str) -> DecodedFill:
    first = fills[0]
    counterparties = _unique_wallets(event.taker for event in fills)
    return _decoded_from_event(
        first,
        status=_unique_status(len(fills), first.side),
        direction=_side_to_direction(first.side) or "unknown",
        maker=wallet,
        taker=first.taker,
        counterparties=counterparties,
    )


def _resolve_taker_observation(
    events: Sequence[_V2Event],
    *,
    wallet: str,
    token: int,
) -> DecodedFill | None:
    same_token = _taker_same_token_fills(events, wallet=wallet, token=token)
    echo = _taker_order_echo(events, wallet=wallet, token=token)
    if not same_token and echo is None:
        return None
    counterparties = _taker_counterparties(events, same_token, wallet=wallet)
    locator = same_token[0] if same_token else echo
    assert locator is not None
    return _decoded_from_event(
        locator,
        status=_taker_status(same_token, counterparties, locator.side, echo),
        direction=_taker_direction_v2(same_token, echo),
        maker=counterparties[0] if counterparties else None,
        taker=wallet,
        counterparties=counterparties,
        fee_event=echo or locator,
    )


def _taker_same_token_fills(
    events: Sequence[_V2Event],
    *,
    wallet: str,
    token: int,
) -> list[_V2Event]:
    return [
        event
        for event in events
        if not event.taker_order and event.taker == wallet and event.token == token
    ]


def _taker_order_echo(
    events: Sequence[_V2Event],
    *,
    wallet: str,
    token: int,
) -> _V2Event | None:
    for event in events:
        if event.taker_order and event.maker == wallet and event.token == token:
            return event
    return None


def _taker_counterparties(
    events: Sequence[_V2Event],
    same_token: Sequence[_V2Event],
    *,
    wallet: str,
) -> tuple[str, ...]:
    source = same_token or [
        event for event in events if not event.taker_order and event.taker == wallet
    ]
    return _unique_wallets(event.maker for event in source)


def _taker_status(
    same_token: Sequence[_V2Event],
    counterparties: Sequence[str],
    side: int,
    echo: _V2Event | None,
) -> str:
    direction = _taker_direction_v2(same_token, echo)
    if direction not in {"buy", "sell"}:
        return "partial"
    if len(same_token) > 1 or len(counterparties) > 1:
        return "partial"
    if _side_to_direction(side) is None:
        return "partial"
    return "ok"


def _taker_direction_v2(
    same_token: Sequence[_V2Event],
    echo: _V2Event | None,
) -> str:
    if echo is not None:
        return _side_to_direction(echo.side) or "unknown"
    maker_dir = _side_to_direction(same_token[0].side)
    if maker_dir is None:
        return "unknown"
    return "sell" if maker_dir == "buy" else "buy"


def _decoded_from_event(
    event: _V2Event,
    *,
    status: str,
    direction: str,
    maker: str | None,
    taker: str | None,
    counterparties: tuple[str, ...],
    fee_event: _V2Event | None = None,
) -> DecodedFill:
    fee_source = fee_event or event
    return DecodedFill(
        status=status,
        onchain_direction=direction,
        block_number=event.block_number,
        log_index=event.log_index,
        fee_usdc=Decimal(fee_source.fee) / _FEE_SCALE,
        counterparty_wallets=counterparties,
        maker=maker,
        taker=taker,
    )


def _unique_status(match_count: int, side: int) -> str:
    if _side_to_direction(side) is None or match_count != 1:
        return "partial"
    return "ok"


def _unique_wallets(wallets: Iterable[str]) -> tuple[str, ...]:
    seen: list[str] = []
    for wallet in wallets:
        if wallet in V2_EXCHANGE_TAKERS or wallet in seen:
            continue
        seen.append(wallet)
    return tuple(seen)


def _try_order_filled_v1(
    log: Mapping[str, object],
    *,
    wallet: str,
    token: int,
    block: int | None,
) -> DecodedFill | None:
    topics = _maker_taker_topics(log)
    if topics is None:
        return None
    maker, taker = topics
    decoded = _decode_v1_data(str(log.get("data") or "0x"))
    if decoded is None:
        return None
    maker_asset, taker_asset, _maker_amt, _taker_amt, fee = decoded
    direction = _direction_for_wallet(wallet, maker, taker, maker_asset, taker_asset, token)
    if direction is None:
        return None
    return _fill_from_match(
        log,
        direction=direction,
        maker=maker,
        taker=taker,
        fee=fee,
        wallet=wallet,
        block=block,
    )


def _maker_taker_topics(log: Mapping[str, object]) -> tuple[str, str] | None:
    topics = _sequence(log.get("topics"))
    if topics is None or len(topics) < 4:
        return None
    return _addr_from_topic(str(topics[2])), _addr_from_topic(str(topics[3]))


def _side_to_direction(side: int) -> str | None:
    if side == _SIDE_BUY:
        return "buy"
    if side == _SIDE_SELL:
        return "sell"
    return None


def _fill_from_match(
    log: Mapping[str, object],
    *,
    direction: str,
    maker: str,
    taker: str,
    fee: int,
    wallet: str,
    block: int | None,
) -> DecodedFill:
    counterparty = taker if wallet == maker else maker
    status = "ok" if direction in {"buy", "sell"} else "partial"
    return DecodedFill(
        status=status,
        onchain_direction=direction,
        block_number=_optional_int(log.get("blockNumber")) or block,
        log_index=_optional_int(log.get("logIndex")),
        fee_usdc=Decimal(fee) / _FEE_SCALE,
        counterparty_wallets=(counterparty,),
        maker=maker,
        taker=taker,
    )


def _direction_for_wallet(
    wallet: str,
    maker: str,
    taker: str,
    maker_asset: int,
    taker_asset: int,
    token: int,
) -> str | None:
    if wallet not in {maker, taker}:
        return None
    if token not in {maker_asset, taker_asset}:
        return None
    if maker_asset != _COLLATERAL_ASSET_ID and taker_asset != _COLLATERAL_ASSET_ID:
        return "unknown"
    if wallet == taker:
        return _taker_direction(maker_asset, taker_asset, token)
    return _maker_direction(maker_asset, taker_asset, token)


def _taker_direction(maker_asset: int, taker_asset: int, token: int) -> str | None:
    # Taker gives takerAssetId, receives makerAssetId.
    if taker_asset == _COLLATERAL_ASSET_ID and maker_asset == token:
        return "buy"
    if maker_asset == _COLLATERAL_ASSET_ID and taker_asset == token:
        return "sell"
    return "unknown"


def _maker_direction(maker_asset: int, taker_asset: int, token: int) -> str | None:
    # Maker gives makerAssetId, receives takerAssetId.
    if maker_asset == _COLLATERAL_ASSET_ID and taker_asset == token:
        return "buy"
    if taker_asset == _COLLATERAL_ASSET_ID and maker_asset == token:
        return "sell"
    return "unknown"


def _mint_merge_or_failed(
    receipt: Mapping[str, object],
    *,
    wallet: str,
    block: int | None,
) -> DecodedFill:
    for log in _logs(receipt):
        kind = _split_merge_kind(log, wallet=wallet)
        if kind is None:
            continue
        return DecodedFill(
            status="partial",
            onchain_direction=kind,
            block_number=_optional_int(log.get("blockNumber")) or block,
            log_index=_optional_int(log.get("logIndex")),
            fee_usdc=None,
            counterparty_wallets=(),
            maker=None,
            taker=None,
        )
    return _failed(block_number=block)


def _split_merge_kind(log: Mapping[str, object], *, wallet: str) -> str | None:
    label = _split_merge_label(_topic0(log))
    if label is None:
        return None
    topics = _sequence(log.get("topics"))
    if topics is None or len(topics) < 2:
        return None
    if _addr_from_topic(str(topics[1])) != wallet:
        return None
    return label


def _split_merge_label(topic: str) -> str | None:
    if topic == POSITION_SPLIT_TOPIC0:
        return "mint"
    if topic == POSITIONS_MERGE_TOPIC0:
        return "merge"
    return None


def _decode_v1_data(data_hex: str) -> tuple[int, int, int, int, int] | None:
    values = _abi_ints(data_hex, _ORDER_FILLED_V1_DATA)
    if values is None or len(values) < 5:
        return None
    return values[0], values[1], values[2], values[3], values[4]


def _decode_v2_data(data_hex: str) -> tuple[int, int, int, int, int] | None:
    values = _abi_ints(data_hex, _ORDER_FILLED_V2_DATA)
    if values is None or len(values) < 5:
        return None
    return values[0], values[1], values[2], values[3], values[4]


def _abi_ints(data_hex: str, types: tuple[str, ...]) -> tuple[int, ...] | None:
    try:
        raw = bytes.fromhex(data_hex[2:] if data_hex.startswith("0x") else data_hex)
        values = abi_decode(types, raw)
    except Exception:
        return None
    return tuple(int(value) for value in values[:5])


def _logs(receipt: Mapping[str, object]) -> Sequence[Mapping[str, object]]:
    logs = _sequence(receipt.get("logs"))
    if logs is None:
        return ()
    narrowed: list[Mapping[str, object]] = []
    for entry in logs:
        mapping = json_object(entry)
        if mapping is not None:
            narrowed.append(mapping)
    return tuple(narrowed)


def _topic0(log: Mapping[str, object]) -> str:
    topics = _sequence(log.get("topics"))
    if topics is None or not topics:
        return ""
    return str(topics[0]).lower()


def _sequence(value: object) -> list[object] | None:
    if not isinstance(value, (list, tuple)):
        return None
    items: list[object] = []
    for raw_item in cast(Sequence[object], value):
        item: object = raw_item
        items.append(item)
    return items


def _addr_from_topic(topic: str) -> str:
    hex_body = topic[2:] if topic.startswith("0x") else topic
    return "0x" + hex_body[-40:].lower()


def _as_hex(value: object) -> str:
    if isinstance(value, bytes):
        return "0x" + value.hex()
    text = str(value)
    if text.startswith("0x"):
        return text.lower()
    return "0x" + text.lower()


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, bytes):
        return int.from_bytes(value, "big")
    text = str(value)
    if text.startswith("0x"):
        return int(text, 16)
    return int(text)


def _parse_token_id(token_id: str) -> int | None:
    try:
        return int(token_id, 0) if token_id.startswith("0x") else int(token_id)
    except ValueError:
        return None


def _failed(*, block_number: int | None = None) -> DecodedFill:
    return DecodedFill(
        status="failed",
        onchain_direction=None,
        block_number=block_number,
        log_index=None,
        fee_usdc=None,
        counterparty_wallets=(),
        maker=None,
        taker=None,
    )


def _partial_ambiguous(first: DecodedFill) -> DecodedFill:
    return DecodedFill(
        status="partial",
        onchain_direction=first.onchain_direction or "unknown",
        block_number=first.block_number,
        log_index=first.log_index,
        fee_usdc=first.fee_usdc,
        counterparty_wallets=first.counterparty_wallets,
        maker=first.maker,
        taker=first.taker,
    )
