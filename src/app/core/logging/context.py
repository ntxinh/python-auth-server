import contextvars

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)
tenant_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "tenant_id", default=None
)
tenant_slug_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "tenant_slug", default=None
)
