from dataclasses import dataclass, field
from uuid import UUID

from app.core.mediator.base import Command
from app.features.auth.domain.tokens import IssuedTokens


@dataclass
class IssueTokenCommand(Command[IssuedTokens]):
    tenant_id: UUID
    client_db_id: UUID
    client_id: str
    user_id: UUID | None
    scopes: list[str]
    issue_refresh: bool = True
    parent_refresh_id: UUID | None = None
    extra_claims: dict[str, str] = field(default_factory=dict)
