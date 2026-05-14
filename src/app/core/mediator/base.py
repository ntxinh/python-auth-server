from typing import Generic, Protocol, TypeVar

TResult = TypeVar("TResult")


class Message(Generic[TResult]):
    pass


class Command(Message[TResult], Generic[TResult]):
    pass


class Query(Message[TResult], Generic[TResult]):
    pass


class Handler(Protocol[TResult]):
    async def __call__(self, msg: Message[TResult]) -> TResult: ...
