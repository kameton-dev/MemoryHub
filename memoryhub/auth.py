"""OAuth access-token verification for the MemoryHub resource server."""

import httpx
from mcp.server.auth.provider import AccessToken, TokenVerifier

from config import settings


class OAuthIntrospectionVerifier(TokenVerifier):
    """Validate OAuth access tokens through the configured RFC 7662 endpoint."""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(5.0),
            auth=(settings.oauth_client_id, settings.oauth_client_secret),
        )

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            response = await self._client.post(
                settings.oauth_introspection_url,
                data={"token": token, "token_type_hint": "access_token"},
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        if not isinstance(payload, dict) or payload.get("active") is not True:
            return None

        issuer = payload.get("iss")
        if issuer and issuer.rstrip("/") != settings.oauth_issuer_url.rstrip("/"):
            return None

        audience = payload.get("aud")
        audiences = audience if isinstance(audience, list) else [audience]
        if settings.public_resource_url not in audiences:
            return None

        scopes = payload.get("scope", "")
        if not isinstance(scopes, str):
            return None

        client_id = payload.get("client_id")
        if not isinstance(client_id, str) or not client_id:
            return None

        expires_at = payload.get("exp")
        if expires_at is not None and (
            not isinstance(expires_at, int) or isinstance(expires_at, bool)
        ):
            return None

        subject = payload.get("sub")
        if subject is not None and not isinstance(subject, str):
            return None

        return AccessToken(
            token=token,
            client_id=client_id,
            scopes=scopes.split(),
            expires_at=expires_at,
            resource=settings.public_resource_url,
            subject=subject,
        )


def require_scope(scope: str) -> AccessToken:
    """Require a scope from the OAuth access token for this MCP request."""
    from mcp.server.auth.middleware.auth_context import get_access_token

    client = get_access_token()
    if client is None:
        raise PermissionError("OAuth authentication required")

    scopes = set(client.scopes)
    if "memory:admin" not in scopes and scope not in scopes:
        raise PermissionError(f"Missing required permission: {scope}")
    return client
