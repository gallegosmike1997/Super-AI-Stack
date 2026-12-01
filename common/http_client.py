"""Shared httpx client management.

Constructing an ``AsyncClient`` per call re-negotiates TCP (and TLS for remote
backends) on every request; a pooled client amortises that across calls. One
client is kept per running event loop: a loop that has been stopped (tests,
reload, worker shutdown) must never have new requests scheduled on it, so the
previous client is closed before a new one is issued.

Client construction still goes through ``httpx.AsyncClient``, so tests can keep
monkeypatching the class the way they always have.
"""

import asyncio
import weakref

import httpx

# (weakref to the loop the client was created on, client)
_CURRENT: tuple[weakref.ref, httpx.AsyncClient] | None = None


async def shared_client(**kwargs: object) -> httpx.AsyncClient:
    """Return the pooled client for the running loop, creating it once.

    Prefer per-request ``timeout=`` over client-level defaults, since the
    client is shared by every kind of call (health probes, streaming, model
    inference) and those need different budgets.
    """
    global _CURRENT
    loop = asyncio.get_running_loop()
    if _CURRENT is not None:
        ref, client = _CURRENT
        if ref() is loop:
            return client
        # The previous loop is gone; its connections can no longer be used.
        await client.aclose()
    client = httpx.AsyncClient(**kwargs)  # type: ignore[arg-type]
    _CURRENT = (weakref.ref(loop), client)
    return client
