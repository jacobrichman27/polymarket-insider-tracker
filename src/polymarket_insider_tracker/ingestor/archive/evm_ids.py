"""Normalize EVM addresses / tx hashes for web3 RPC calls."""

from __future__ import annotations

from eth_typing import ChecksumAddress

__all__ = ["checksum_evm_address", "normalize_tx_hash"]


def checksum_evm_address(raw: object) -> ChecksumAddress | None:
    """Return EIP-55 checksum address, or None if not a 20-byte hex address.

    Lower/mixed-case inputs are accepted; web3 ``get_code`` / ``get_transaction``
    reject non-checksum mixed case with ``InvalidAddress``.
    """
    text = _hex_text(raw)
    if text is None or len(text) != 42:
        return None
    try:
        from web3 import Web3

        return Web3.to_checksum_address(text.lower())
    except Exception:
        return None


def normalize_tx_hash(raw: object) -> str | None:
    """Return ``0x`` + 64 hex chars, or None."""
    text = _hex_text(raw)
    if text is None or len(text) != 66:
        return None
    body = text[2:]
    if any(ch not in "0123456789abcdefABCDEF" for ch in body):
        return None
    return "0x" + body.lower()


def _hex_text(raw: object) -> str | None:
    from_bytes = _hex_from_bytes_like(raw)
    if from_bytes is not None:
        return from_bytes
    return _hex_from_str(raw)


def _hex_from_bytes_like(raw: object) -> str | None:
    if isinstance(raw, (bytes, bytearray)):
        return "0x" + bytes(raw).hex()
    if isinstance(raw, memoryview):
        return "0x" + raw.tobytes().hex()
    if raw is None or isinstance(raw, (bool, str)):
        return None
    converted = _bytes_from_buffer(raw)
    if converted is None:
        return None
    return "0x" + converted.hex()


def _bytes_from_buffer(raw: object) -> bytes | None:
    direct = _direct_bytes(raw)
    if direct is not None:
        return direct
    return _bytes_from_tobytes(raw)


def _direct_bytes(raw: object) -> bytes | None:
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    if isinstance(raw, memoryview):
        return raw.tobytes()
    return None


def _bytes_from_tobytes(raw: object) -> bytes | None:
    to_bytes = getattr(raw, "tobytes", None)
    if not callable(to_bytes):
        return None
    try:
        converted: object = to_bytes()
    except Exception:
        return None
    return _direct_bytes(converted)


def _hex_from_str(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text.startswith("0x") and not text.startswith("0X"):
        return None
    return "0x" + text[2:]
