"""OAuth access-token verification for the MemoryHub resource server."""

import time

import httpx
from mcp.server.auth.provider import AccessToken, TokenVerifier

from auth_mappers import map_access_scopes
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
        if "iss" in payload and (
            not isinstance(issuer, str)
            or not issuer
            or issuer.rstrip("/") != settings.oauth_issuer_url.rstrip("/")
        ):
            return None

        audience = payload.get("aud")
        if isinstance(audience, str):
            audiences = [audience]
        elif isinstance(audience, list) and all(
            isinstance(value, str) for value in audience
        ):
            audiences = audience
        else:
            return None
        if not set(audiences).intersection(settings.oauth_expected_audiences):
            return None

        scopes = payload.get("scope", "")
        if not isinstance(scopes, str):
            return None

        client_id = payload.get("client_id") or payload.get("azp")
        if (
            not isinstance(client_id, str)
            or not client_id
            or (
                payload.get("client_id") is not None
                and payload.get("azp") is not None
                and payload["client_id"] != payload["azp"]
            )
        ):
            return None

        expires_at = payload.get("exp")
        if "exp" in payload and (
            not isinstance(expires_at, int)
            or isinstance(expires_at, bool)
            or expires_at is None
            or expires_at <= time.time()
        ):
            return None

        subject = payload.get("sub")
        if "sub" in payload and (
            not isinstance(subject, str) or not subject
        ):
            return None

        mapped_scopes = map_access_scopes(
            payload, set(scopes.split()), settings
        )

        return AccessToken(
            token=token,
            client_id=client_id,
            scopes=sorted(mapped_scopes),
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
