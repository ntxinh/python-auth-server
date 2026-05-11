from typing import Any
from uuid import UUID

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from app.core.db.base import TenantScoped
from app.core.errors.exceptions import MissingTenantContext
from app.core.tenancy.context import current_tenant_id


@event.listens_for(Session, "do_orm_execute")
def _add_tenant_filter(state: ORMExecuteState) -> None:
    if not (state.is_select or state.is_update or state.is_delete):
        return
    tid = current_tenant_id()
    for desc in state.all_mappers:
        if issubclass(desc.class_, TenantScoped):
            if tid is None:
                raise MissingTenantContext(
                    f"Tenant-scoped query on {desc.class_.__name__} without tenant context"
                )
            state.statement = state.statement.options(
                with_loader_criteria(
                    desc.class_,
                    lambda cls, t=tid: cls.tenant_id == t,
                    include_aliases=True,
                )
            )


@event.listens_for(Session, "before_flush")
def _set_tenant_on_insert(session: Session, _flush_ctx: Any, _instances: Any) -> None:
    tid = current_tenant_id()
    for obj in session.new:
        if isinstance(obj, TenantScoped) and getattr(obj, "tenant_id", None) is None:
            if tid is None:
                raise MissingTenantContext(
                    f"Inserting {type(obj).__name__} without tenant context"
                )
            obj.tenant_id = UUID(str(tid))
