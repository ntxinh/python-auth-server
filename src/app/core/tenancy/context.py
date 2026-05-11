import contextvars
from dataclasses import dataclass
from uuid import UUID

_tenant_id_var: contextvars.ContextVar[UUID | None] = contextvars.ContextVar(
    "tenant_id", default=None
)


@dataclass(frozen=True, slots=True)
class TenantContext:
    id: UUID
    slug: str


def current_tenant_id() -> UUID | None:
    return _tenant_id_var.get()


def set_tenant_id(tid: UUID | None) -> contextvars.Token[UUID | None]:
    return _tenant_id_var.set(tid)


def reset_tenant_id(token: contextvars.Token[UUID | None]) -> None:
    _tenant_id_var.reset(token)
