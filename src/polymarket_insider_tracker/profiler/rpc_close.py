"""Disconnect AsyncHTTPProvider sessions owned by web3 handles."""

from __future__ import annotations

from collections.abc import Awaitable

__all__ = ["disconnect_web3"]


async def disconnect_web3(handle: object) -> None:
    """Close the HTTP session on ``handle`` when the provider exposes disconnect."""
    provider = getattr(handle, "provider", None)
    disconnect = getattr(provider, "disconnect", None)
    if not callable(disconnect):
        return
    result = disconnect()
    if isinstance(result, Awaitable):
        await result
