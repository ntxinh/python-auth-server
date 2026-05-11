"""Single import that brings every ORM model into Base.metadata.

Used by alembic env.py and by lifespan for create_all in dev shortcuts.
Do NOT import from here in app code; import the specific model module instead.
"""
from app.core.ratelimit.models import RateLimitBucketModel  # noqa: F401
from app.features.auth.infrastructure.models import (  # noqa: F401
    RefreshTokenModel,
    SigningKeyModel,
)
from app.features.clients.infrastructure.models import OAuthClientModel  # noqa: F401
from app.features.scopes.infrastructure.models import ScopeModel  # noqa: F401
from app.features.sso.infrastructure.models import SsoTicketModel  # noqa: F401
from app.features.tenants.infrastructure.models import TenantModel  # noqa: F401
from app.features.users.infrastructure.models import UserModel  # noqa: F401
