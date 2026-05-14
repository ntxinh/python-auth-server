from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from app.core.mediator.base import Message
from app.core.mediator.registry import HandlerRegistry

log = structlog.get_logger("mediator")


class Mediator:
    def __init__(self, registry: HandlerRegistry) -> None:
        self._registry = registry

    async def send(self, msg: Message[Any]) -> Any:
        handler = self._registry.get(msg)
        name = type(msg).__name__
        log.debug("dispatch", message=name)
        return await handler(msg)


__all__ = ["Mediator", "HandlerRegistry"]
