"""Injectable adapters. Preserve the existing client fallback policy."""
from dataclasses import dataclass
from typing import Any, Awaitable, Callable
from . import openai_client

Adapter = Callable[..., Awaitable[Any]]


async def disabled(*args, **kwargs):
    raise RuntimeError("Provider disabled")


@dataclass(frozen=True)
class Providers:
    realtime: Adapter
    reasoning: Adapter
    transcription: Adapter
    speech: Adapter
    embedding: Adapter = disabled


async def realtime(payload):
    from .live import _create_remote
    return await _create_remote(payload)


current = Providers(realtime, lambda **kw: openai_client.respond(**kw),
                    lambda *a, **kw: openai_client.transcribe(*a, **kw),
                    lambda *a: openai_client.synthesize(*a))
