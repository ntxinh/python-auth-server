from typing import Any

from app.core.mediator.base import Handler, Message


class HandlerRegistry:
    def __init__(self) -> None:
        self._handlers: dict[type, Handler[Any]] = {}

    def register(self, msg_type: type, handler: Handler[Any]) -> None:
        if msg_type in self._handlers:
            raise RuntimeError(f"Handler already registered for {msg_type}")
        self._handlers[msg_type] = handler

    def get(self, msg: Message[Any]) -> Handler[Any]:
        h = self._handlers.get(type(msg))
        if h is None:
            raise RuntimeError(f"No handler for {type(msg).__name__}")
        return h
