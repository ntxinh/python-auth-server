from dataclasses import dataclass


@dataclass
class AppError(Exception):
    code: str
    message: str
    status_code: int = 500


class ValidationError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("validation_error", message, 400)


class AuthenticationError(AppError):
    def __init__(self, message: str = "Not authenticated") -> None:
        super().__init__("not_authenticated", message, 401)


class AuthorizationError(AppError):
    def __init__(self, message: str = "Forbidden") -> None:
        super().__init__("forbidden", message, 403)


class NotFoundError(AppError):
    def __init__(self, message: str = "Not found") -> None:
        super().__init__("not_found", message, 404)


class ConflictError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("conflict", message, 409)


class RateLimitedError(AppError):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("rate_limited", "Rate limit exceeded", 429)
        self.retry_after = retry_after_seconds


class TenantError(AppError):
    pass


class MissingTenantContext(TenantError):
    def __init__(self, message: str = "x-tenant-id header required") -> None:
        super().__init__("tenant_required", message, 400)


class TenantInactive(TenantError):
    def __init__(self) -> None:
        super().__init__("tenant_inactive", "Tenant is inactive", 403)


class OAuthError(AppError):
    """RFC 6749 §5.2 error - serialized as OAuth body, not problem+json."""


class InvalidRequest(OAuthError):
    def __init__(self, description: str = "") -> None:
        super().__init__("invalid_request", description, 400)


class InvalidClient(OAuthError):
    def __init__(self, description: str = "") -> None:
        super().__init__("invalid_client", description, 401)


class InvalidGrant(OAuthError):
    def __init__(self, description: str = "") -> None:
        super().__init__("invalid_grant", description, 400)


class UnauthorizedClient(OAuthError):
    def __init__(self, description: str = "") -> None:
        super().__init__("unauthorized_client", description, 400)


class UnsupportedGrantType(OAuthError):
    def __init__(self, description: str = "") -> None:
        super().__init__("unsupported_grant_type", description, 400)


class InvalidScope(OAuthError):
    def __init__(self, description: str = "") -> None:
        super().__init__("invalid_scope", description, 400)
