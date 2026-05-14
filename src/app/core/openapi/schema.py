from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.settings import Settings


def apply_openapi(app: FastAPI, settings: Settings) -> None:
    def custom() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title="Auth Server",
            version=app.version,
            description="Multi-tenant OAuth 2.0 authorization server",
            routes=app.routes,
            servers=[{"url": str(settings.issuer_url)}],
        )
        comps = schema.setdefault("components", {})
        security = comps.setdefault("securitySchemes", {})
        security["bearer"] = {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
        security["oauth2_password"] = {
            "type": "oauth2",
            "flows": {
                "password": {
                    "tokenUrl": f"{settings.issuer_url}connect/token",
                    "scopes": {s: s for s in settings.oauth_scopes_supported},
                }
            },
        }
        security["oauth2_client_credentials"] = {
            "type": "oauth2",
            "flows": {
                "clientCredentials": {
                    "tokenUrl": f"{settings.issuer_url}connect/token",
                    "scopes": {s: s for s in settings.oauth_scopes_supported},
                }
            },
        }
        # Document X-Tenant-Id on every non-exempt path
        exempt = {
            "/health",
            "/ready",
            "/.well-known/openid-configuration",
            "/.well-known/jwks",
            "/connect/token",
        }
        param = {
            "name": "x-tenant-id",
            "in": "header",
            "required": False,
            "schema": {"type": "string"},
            "description": "Tenant slug. Required for tenant-scoped routes.",
        }
        for path, item in schema.get("paths", {}).items():
            if path in exempt:
                continue
            for method in ("get", "post", "put", "delete", "patch"):
                op = item.get(method)
                if op is None:
                    continue
                params = op.setdefault("parameters", [])
                if not any(p.get("name") == "x-tenant-id" for p in params):
                    params.append(param)
        app.openapi_schema = schema
        return schema

    app.openapi = custom  # type: ignore[assignment]
