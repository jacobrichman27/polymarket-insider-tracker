"""Closed onchain_direction vocabulary and OrderFilled decode (T059)."""

from __future__ import annotations

from decimal import Decimal

from eth_abi.abi import encode as abi_encode

from polymarket_insider_tracker.ingestor.archive.receipt_decode import (
    ONCHAIN_DIRECTIONS,
    ORDER_FILLED_TOPIC0,
    ORDER_FILLED_V2_TOPIC0,
    POSITION_SPLIT_TOPIC0,
    DecodedFill,
    apply_decoded_fill,
    decode_receipt_for_trade,
    normalize_receipt,
)
from tests.ingestor.featured_enrichment_harness import stamp, trade_row


def _pad_addr(addr: str) -> str:
    return "0x" + addr.lower().replace("0x", "").rjust(64, "0")


def _order_filled_log(
    *,
    maker: str,
    taker: str,
    maker_asset: int,
    taker_asset: int,
    fee: int = 1_000_000,
    log_index: int = 7,
    block_number: int = 99,
) -> dict[str, object]:
    data = abi_encode(
        ["uint256", "uint256", "uint256", "uint256", "uint256"],
        [maker_asset, taker_asset, 100, 50, fee],
    )
    return {
        "topics": [
            ORDER_FILLED_TOPIC0,
            "0x" + "11" * 32,
            _pad_addr(maker),
            _pad_addr(taker),
        ],
        "data": "0x" + data.hex(),
        "logIndex": log_index,
        "blockNumber": block_number,
    }


def test_onchain_direction_vocabulary_is_closed() -> None:
    assert frozenset({"buy", "sell", "mint", "merge", "unknown"}) == ONCHAIN_DIRECTIONS


def test_decode_taker_buy_collateral_for_token() -> None:
    token = 12345
    wallet = "0xabc0000000000000000000000000000000000001"
    maker = "0xdef0000000000000000000000000000000000002"
    receipt = {
        "blockNumber": 99,
        "logs": [
            _order_filled_log(
                maker=maker,
                taker=wallet,
                maker_asset=token,
                taker_asset=0,
            )
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=wallet, token_id=str(token))
    assert fill.status == "ok"
    assert fill.onchain_direction == "buy"
    assert fill.log_index == 7
    assert fill.block_number == 99
    assert fill.fee_usdc == Decimal("1")
    assert fill.counterparty_wallets == (maker,)


def test_decode_maker_sell_token_for_collateral() -> None:
    token = 99
    wallet = "0xabc0000000000000000000000000000000000001"
    taker = "0xdef0000000000000000000000000000000000002"
    receipt = {
        "blockNumber": 10,
        "logs": [
            _order_filled_log(
                maker=wallet,
                taker=taker,
                maker_asset=token,
                taker_asset=0,
                log_index=3,
            )
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=wallet, token_id=str(token))
    assert fill.status == "ok"
    assert fill.onchain_direction == "sell"
    assert fill.log_index == 3


def test_decode_v2_order_filled_maker_buy() -> None:
    token = 12345
    wallet = "0xabc0000000000000000000000000000000000001"
    taker = "0xdef0000000000000000000000000000000000002"
    data = abi_encode(
        ["uint8", "uint256", "uint256", "uint256", "uint256", "bytes32", "bytes32"],
        [0, token, 100, 50, 250_000, b"\x00" * 32, b"\x00" * 32],
    )
    receipt = {
        "blockNumber": 12,
        "logs": [
            {
                "topics": [
                    ORDER_FILLED_V2_TOPIC0,
                    "0x" + "33" * 32,
                    _pad_addr(wallet),
                    _pad_addr(taker),
                ],
                "data": "0x" + data.hex(),
                "logIndex": 2,
                "blockNumber": 12,
            }
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=wallet, token_id=str(token))
    assert fill.status == "ok"
    assert fill.onchain_direction == "buy"
    assert fill.log_index == 2
    assert fill.fee_usdc == Decimal("0.25")


def test_decode_position_split_as_mint() -> None:
    wallet = "0xabc0000000000000000000000000000000000001"
    receipt = {
        "blockNumber": 5,
        "logs": [
            {
                "topics": [
                    POSITION_SPLIT_TOPIC0,
                    _pad_addr(wallet),
                    "0x" + "00" * 32,
                    "0x" + "00" * 32,
                ],
                "data": "0x",
                "logIndex": 1,
                "blockNumber": 5,
            }
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=wallet, token_id="1")
    assert fill.status == "partial"
    assert fill.onchain_direction == "mint"
    assert fill.log_index == 1


_EXCHANGE = "0xe111180000d2663c0091e4f400237545b87b996b"
_MAKER = "0xdef0000000000000000000000000000000000002"
_TAKER = "0xabc0000000000000000000000000000000000001"
_TOKEN = 12345
_COMPLEMENT = 99999


def _v2_order_filled_log(
    *,
    maker: str,
    taker: str,
    token: int,
    side: int,
    log_index: int,
    fee: int = 250_000,
    block_number: int = 12,
) -> dict[str, object]:
    data = abi_encode(
        ["uint8", "uint256", "uint256", "uint256", "uint256", "bytes32", "bytes32"],
        [side, token, 100, 50, fee, b"\x00" * 32, b"\x00" * 32],
    )
    return {
        "topics": [
            ORDER_FILLED_V2_TOPIC0,
            "0x" + "33" * 32,
            _pad_addr(maker),
            _pad_addr(taker),
        ],
        "data": "0x" + data.hex(),
        "logIndex": log_index,
        "blockNumber": block_number,
    }


def test_normalize_receipt_decode_matches_list_receipt() -> None:
    receipt = {
        "blockNumber": 12,
        "logs": [
            _v2_order_filled_log(
                maker=_MAKER,
                taker=_TAKER,
                token=_TOKEN,
                side=0,
                log_index=2,
            )
        ],
    }
    listed = decode_receipt_for_trade(receipt, proxy_wallet=_MAKER, token_id=str(_TOKEN))
    normalized = decode_receipt_for_trade(
        normalize_receipt(receipt),
        proxy_wallet=_MAKER,
        token_id=str(_TOKEN),
    )
    assert listed.status == "ok"
    assert normalized == listed


def test_decode_v2_taker_echo_is_one_fill() -> None:
    receipt = {
        "blockNumber": 12,
        "logs": [
            _v2_order_filled_log(
                maker=_MAKER,
                taker=_TAKER,
                token=_TOKEN,
                side=1,
                log_index=4,
            ),
            _v2_order_filled_log(
                maker=_TAKER,
                taker=_EXCHANGE,
                token=_TOKEN,
                side=0,
                log_index=6,
            ),
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=_TAKER, token_id=str(_TOKEN))
    assert fill.status == "ok"
    assert fill.onchain_direction == "buy"
    assert fill.log_index == 4
    assert fill.maker == _MAKER
    assert fill.taker == _TAKER
    assert fill.counterparty_wallets == (_MAKER,)


def test_decode_v2_complementary_taker_order_is_taker() -> None:
    receipt = {
        "blockNumber": 12,
        "logs": [
            _v2_order_filled_log(
                maker=_MAKER,
                taker=_TAKER,
                token=_COMPLEMENT,
                side=0,
                log_index=8,
            ),
            _v2_order_filled_log(
                maker=_TAKER,
                taker=_EXCHANGE,
                token=_TOKEN,
                side=0,
                log_index=10,
            ),
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=_TAKER, token_id=str(_TOKEN))
    assert fill.status == "ok"
    assert fill.onchain_direction == "buy"
    assert fill.log_index == 10
    assert fill.maker == _MAKER
    assert fill.taker == _TAKER
    assert fill.counterparty_wallets == (_MAKER,)
    assert _EXCHANGE not in fill.counterparty_wallets


def test_decode_v2_complementary_taker_sweep_stays_partial() -> None:
    other_maker = "0xaaa0000000000000000000000000000000000003"
    receipt = {
        "blockNumber": 12,
        "logs": [
            _v2_order_filled_log(
                maker=_MAKER,
                taker=_TAKER,
                token=_COMPLEMENT,
                side=0,
                log_index=8,
            ),
            _v2_order_filled_log(
                maker=other_maker,
                taker=_TAKER,
                token=_COMPLEMENT,
                side=0,
                log_index=9,
            ),
            _v2_order_filled_log(
                maker=_TAKER,
                taker=_EXCHANGE,
                token=_TOKEN,
                side=0,
                log_index=10,
            ),
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=_TAKER, token_id=str(_TOKEN))
    assert fill.status == "partial"
    assert fill.taker == _TAKER
    assert set(fill.counterparty_wallets) == {_MAKER, other_maker}


def test_decode_v2_taker_sweep_stays_partial() -> None:
    other_maker = "0xaaa0000000000000000000000000000000000003"
    receipt = {
        "blockNumber": 12,
        "logs": [
            _v2_order_filled_log(
                maker=_MAKER,
                taker=_TAKER,
                token=_TOKEN,
                side=1,
                log_index=4,
            ),
            _v2_order_filled_log(
                maker=other_maker,
                taker=_TAKER,
                token=_TOKEN,
                side=1,
                log_index=5,
            ),
            _v2_order_filled_log(
                maker=_TAKER,
                taker=_EXCHANGE,
                token=_TOKEN,
                side=0,
                log_index=6,
            ),
        ],
    }
    fill = decode_receipt_for_trade(receipt, proxy_wallet=_TAKER, token_id=str(_TOKEN))
    assert fill.status == "partial"
    assert fill.onchain_direction == "buy"
    assert fill.taker == _TAKER
    assert fill.maker == _MAKER
    assert set(fill.counterparty_wallets) == {_MAKER, other_maker}


def test_apply_decoded_fill_clears_fields_when_failed() -> None:
    trade = trade_row(observation_id="o", trade_ts=stamp())
    trade.onchain_direction = "buy"
    trade.log_index = 9
    trade.block_number = 3
    trade.fee_usdc = Decimal("0.1")
    trade.maker_wallet = "0xm"
    trade.taker_wallet = "0xt"
    trade.counterparty_wallets = ["0xcp"]
    fill = DecodedFill(
        status="failed",
        onchain_direction=None,
        block_number=None,
        log_index=None,
        fee_usdc=None,
        counterparty_wallets=(),
        maker=None,
        taker=None,
    )
    assert apply_decoded_fill(trade, fill) == "failed"
    assert trade.onchain_direction is None
    assert trade.log_index is None
    assert trade.maker_wallet is None
    assert trade.taker_wallet is None
    assert trade.counterparty_wallets is None


def test_apply_decoded_fill_writes_trade_fields() -> None:
    trade = trade_row(observation_id="o", trade_ts=stamp())
    fill = DecodedFill(
        status="ok",
        onchain_direction="buy",
        block_number=8,
        log_index=2,
        fee_usdc=Decimal("0.1"),
        counterparty_wallets=("0xcp",),
        maker="0xm",
        taker="0xt",
    )
    assert apply_decoded_fill(trade, fill) == "ok"
    assert trade.onchain_direction == "buy"
    assert trade.block_number == 8
    assert trade.log_index == 2
    assert trade.fee_usdc == Decimal("0.1")
    assert trade.counterparty_wallets == ["0xcp"]
    assert trade.maker_wallet == "0xm"
    assert trade.taker_wallet == "0xt"
