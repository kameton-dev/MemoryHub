
import hashlib
from contextvars import ContextVar
from dataclasses import dataclass

from sqlalchemy import select

from database import SessionLocal, APIToken


@dataclass(frozen=True)
class AuthenticatedClient:
    client_id: str
    scopes: frozenset[str]


current_client: ContextVar[
    AuthenticatedClient | None
] = ContextVar("memoryhub_client", default=None)


def hash_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def verify_token(token: str) -> AuthenticatedClient | None:
    token_hash = hash_token(token)

    with SessionLocal() as session:
        record = session.scalar(
            select(APIToken).where(
                APIToken.token_hash == token_hash,
                APIToken.revoked.is_(False),
            )
        )

        if record is None:
            return None

        return AuthenticatedClient(
            client_id=record.name,
            scopes=frozenset(record.scopes.split()),
        )


def require_scope(scope: str):
    client = current_client.get()

    if client is None:
        raise PermissionError("Authentication required")

    if "memory:admin" in client.scopes:
        return client

    if scope not in client.scopes:
        raise PermissionError(
            f"Missing required permission: {scope}"
        )

    return client
