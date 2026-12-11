"""Provider-specific OAuth claim mapping, isolated from token validation."""

from collections.abc import Callable
from typing import Any

from config import Settings


ClaimMapper = Callable[[dict[str, Any], set[str], Settings], set[str]]


def scopes_mapper(
    payload: dict[str, Any], scopes: set[str], settings: Settings
) -> set[str]:
    """Keep standard OAuth scope claims unchanged."""
    return scopes


def zitadel_project_roles_mapper(
    payload: dict[str, Any], scopes: set[str], settings: Settings
) -> set[str]:
    """Map only configured MemoryHub project roles to MemoryHub scopes."""
    project_id = settings.zitadel_roles_project_id
    if not project_id:
        return scopes

    claim_name = f"urn:zitadel:iam:org:project:{project_id}:roles"
    role_claim = payload.get(claim_name)

    if isinstance(role_claim, dict):
        role_entries = [role_claim]
    elif isinstance(role_claim, list):
        role_entries = role_claim
    else:
        return scopes

    granted_roles: set[str] = set()
    for entry in role_entries:
        if not isinstance(entry, dict):
            continue
        for role, organizations in entry.items():
            # ZITADEL role claims map each role key to organization IDs and
            # domains; ignore malformed entries and roles from other projects.
            if (
                isinstance(role, str)
                and isinstance(organizations, dict)
                and organizations
                and all(
                    isinstance(org_id, str) and isinstance(domain, str)
                    for org_id, domain in organizations.items()
                )
            ):
                granted_roles.add(role)

    role_to_scope = {
        settings.zitadel_read_role: "memory:read",
        settings.zitadel_write_role: "memory:write",
    }
    if settings.zitadel_admin_role:
        role_to_scope[settings.zitadel_admin_role] = "memory:admin"

    scopes.update(
        scope for role, scope in role_to_scope.items() if role in granted_roles
    )
    return scopes


CLAIM_MAPPERS: dict[str, ClaimMapper] = {
    "scopes": scopes_mapper,
    "zitadel_project_roles": zitadel_project_roles_mapper,
}


def map_access_scopes(
    payload: dict[str, Any], scopes: set[str], settings: Settings
) -> set[str]:
    mapper = CLAIM_MAPPERS[settings.oauth_claim_mapper]
    return mapper(payload, scopes, settings)
