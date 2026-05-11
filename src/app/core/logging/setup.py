import logging

import structlog

from app.core.logging.context import request_id_var, tenant_id_var, tenant_slug_var
from app.core.logging.loguru_sink import LoguruHandler, configure_loguru
from app.settings import Settings


def _bind_contextvars(_, __, event_dict):
    rid = request_id_var.get()
    tid = tenant_id_var.get()
    tsl = tenant_slug_var.get()
    if rid:
        event_dict.setdefault("request_id", rid)
    if tid:
        event_dict.setdefault("tenant_id", tid)
    if tsl:
        event_dict.setdefault("tenant_slug", tsl)
    return event_dict


def configure_logging(settings: Settings) -> None:
    level = settings.log_level.upper()
    configure_loguru(env=settings.env, level=level)

    renderer: structlog.types.Processor
    if settings.log_format == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        _bind_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.EventRenamer("message"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        renderer,
    ]

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(level)
        ),
        cache_logger_on_first_use=True,
    )

    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    root.addHandler(LoguruHandler())
    root.setLevel(level)

    # Quiet sqlalchemy engine echo at WARN unless explicitly DEBUG
    for name in ("uvicorn", "uvicorn.access", "sqlalchemy.engine"):
        lg = logging.getLogger(name)
        lg.handlers = []
        lg.propagate = True
