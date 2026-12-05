"""Roles and permission scopes for dashboard accounts.

The dashboard supports multiple login accounts. Every account carries a role
that defines a default permission set, and may override that set with an
explicit scope list.
"""

from __future__ import annotations

ROLE_MEMBER = "member"
ROLE_ADMIN = "admin"
ROLE_ROOT = "root"

ROLES = (ROLE_MEMBER, ROLE_ADMIN, ROLE_ROOT)

SCOPE_ACCOUNT = "account"

# Every scope that a dashboard account can hold. The names match the
# `x-astrbot-scope` values used by the OpenAPI specification.
ALL_SCOPES = (
    SCOPE_ACCOUNT,
    "bot",
    "chat",
    "config",
    "data",
    "file",
    "im",
    "mcp",
    "persona",
    "plugin",
    "provider",
    "skill",
    "system",
)

# The root role always owns every scope, so the wildcard is used instead of
# listing them one by one.
ROOT_SCOPES = ("*",)

ROLE_DEFAULT_SCOPES: dict[str, tuple[str, ...]] = {
    ROLE_ROOT: ROOT_SCOPES,
    # Admins manage the bot but may not manage the accounts themselves.
    ROLE_ADMIN: tuple(scope for scope in ALL_SCOPES if scope != SCOPE_ACCOUNT),
    # Members may talk to the bot and read their own history.
    ROLE_MEMBER: ("chat", "data", "persona"),
}


def normalize_role(role: str | None) -> str:
    """Return a valid role name, falling back to the least privileged one.

    Args:
        role: Role name to validate.

    Returns:
        The validated role name.
    """
    candidate = str(role or "").strip().lower()
    if candidate in ROLES:
        return candidate
    return ROLE_MEMBER


def normalize_scopes(scopes: object) -> list[str] | None:
    """Return the custom scope list of an account, or None when unset.

    Args:
        scopes: Raw scope list read from storage or a request payload.

    Returns:
        The validated scope list, or None when the account follows its role.
    """
    if scopes is None:
        return None
    if isinstance(scopes, str):
        scopes = [scopes]
    if not isinstance(scopes, (list, tuple, set)):
        return None
    known = set(ALL_SCOPES)
    result: list[str] = []
    for scope in scopes:
        if not isinstance(scope, str):
            continue
        candidate = scope.strip()
        if candidate in known and candidate not in result:
            result.append(candidate)
    return result


def effective_scopes(role: str | None, custom_scopes: object = None) -> list[str]:
    """Return the scopes an account actually owns.

    The root role always owns every scope. Other roles follow their role
    default unless the account carries an explicit scope list.

    Args:
        role: Role of the account.
        custom_scopes: Explicit scope list of the account, if any.

    Returns:
        The list of scopes the account owns.
    """
    normalized_role = normalize_role(role)
    if normalized_role == ROLE_ROOT:
        return list(ROOT_SCOPES)

    custom = normalize_scopes(custom_scopes)
    if custom is None:
        return list(ROLE_DEFAULT_SCOPES[normalized_role])
    return custom


def has_scope(scopes: list[str] | None, required: str) -> bool:
    """Check whether a scope list grants the required scope.

    Args:
        scopes: Scopes owned by the caller.
        required: Scope the endpoint requires.

    Returns:
        True when the scope is granted.
    """
    if not scopes:
        return False
    return "*" in scopes or required in scopes
