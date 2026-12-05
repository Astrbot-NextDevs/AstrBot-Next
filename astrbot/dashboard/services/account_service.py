"""Management of the dashboard login accounts."""

from __future__ import annotations

from astrbot.core.config.astrbot_config import AstrBotConfig
from astrbot.core.db import BaseDatabase
from astrbot.core.utils.auth_password import (
    hash_dashboard_password,
    validate_dashboard_password,
    verify_dashboard_password,
)
from astrbot.core.utils.dashboard_accounts import (
    ALL_SCOPES,
    ROLE_DEFAULT_SCOPES,
    ROLE_ROOT,
    ROLES,
    effective_scopes,
    normalize_role,
    normalize_scopes,
)
from astrbot.dashboard.password_state import set_dashboard_password_hashes


class AccountServiceError(Exception):
    """Raised when an account operation is rejected."""


class AccountService:
    """Create, update and remove the dashboard login accounts."""

    def __init__(self, db: BaseDatabase, config: AstrBotConfig) -> None:
        self.db = db
        self.config = config

    def default_username(self) -> str:
        """Return the username of the default account."""
        return str(self.config["dashboard"].get("username", "") or "").strip()

    @staticmethod
    def role_catalog() -> list[dict]:
        """Return the roles and the scopes they grant.

        Returns:
            A list describing every role and its default scopes.
        """
        return [
            {
                "role": role,
                "scopes": list(ROLE_DEFAULT_SCOPES[role]),
            }
            for role in ROLES
        ]

    @staticmethod
    def scope_catalog() -> list[str]:
        """Return every scope an account may hold."""
        return list(ALL_SCOPES)

    async def list_accounts(self, default_username: str) -> list[dict]:
        """List every account.

        Args:
            default_username: Username of the default account.

        Returns:
            The public description of every account.
        """
        accounts = await self.db.list_dashboard_accounts()
        result = []
        for account in accounts:
            result.append(
                {
                    "username": account.username,
                    "role": account.role,
                    "scopes": effective_scopes(account.role, account.scopes),
                    "custom_scopes": account.scopes,
                    "enabled": account.enabled,
                    "is_default": account.username == default_username,
                    "last_login_at": (
                        account.last_login_at.isoformat()
                        if account.last_login_at
                        else None
                    ),
                    "created_at": (
                        account.created_at.isoformat() if account.created_at else None
                    ),
                }
            )
        return result

    async def create_account(
        self,
        *,
        username: str,
        password: str,
        role: str,
        scopes: object = None,
        enabled: bool = True,
        default_username: str = "",
    ) -> dict:
        """Create a new dashboard account.

        Args:
            username: Username of the new account.
            password: Plaintext password of the new account.
            role: Role of the new account.
            scopes: Explicit scope list, or None to follow the role.
            enabled: Whether the account may sign in.
            default_username: Username of the default account.

        Returns:
            The public description of the new account.

        Raises:
            AccountServiceError: When the request is rejected.
        """
        name = str(username or "").strip()
        if len(name) < 3:
            raise AccountServiceError("用户名长度至少3位")
        if name == default_username:
            raise AccountServiceError("该用户名已被占用")
        if await self.db.get_dashboard_account(name):
            raise AccountServiceError("该用户名已被占用")
        try:
            validate_dashboard_password(password)
        except ValueError as exc:
            raise AccountServiceError(str(exc)) from exc

        normalized_role = normalize_role(role)
        if normalized_role == ROLE_ROOT:
            raise AccountServiceError("只有默认账户拥有 root 角色")
        custom_scopes = normalize_scopes(scopes)

        account = await self.db.create_dashboard_account(
            username=name,
            password_hash=hash_dashboard_password(password),
            role=normalized_role,
            scopes=custom_scopes,
            enabled=enabled,
        )
        return {
            "username": account.username,
            "role": account.role,
            "scopes": effective_scopes(account.role, account.scopes),
            "custom_scopes": account.scopes,
            "enabled": account.enabled,
            "is_default": False,
            "last_login_at": None,
            "created_at": account.created_at.isoformat()
            if account.created_at
            else None,
        }

    async def update_account(
        self,
        username: str,
        *,
        password: str | None = None,
        role: str | None = None,
        scopes: object = None,
        scopes_provided: bool = False,
        enabled: bool | None = None,
        default_username: str = "",
    ) -> dict:
        """Update a dashboard account.

        Args:
            username: Username of the account to update.
            password: New plaintext password, or None to keep the current one.
            role: New role, or None to keep the current one.
            scopes: Explicit scope list.
            scopes_provided: Whether the caller supplied a scope list.
            enabled: Whether the account may sign in.
            default_username: Username of the default account.

        Returns:
            The public description of the updated account.

        Raises:
            AccountServiceError: When the request is rejected.
        """
        account = await self.db.get_dashboard_account(username)
        if not account:
            raise AccountServiceError("账户不存在", 404)

        is_default = account.username == default_username
        new_role = account.role
        if role is not None:
            new_role = normalize_role(role)
            if new_role == ROLE_ROOT and not is_default:
                raise AccountServiceError("只有默认账户拥有 root 角色")
            if new_role != ROLE_ROOT and is_default:
                raise AccountServiceError("默认账户必须保持 root 角色")

        password_hash = None
        if password:
            try:
                validate_dashboard_password(password)
            except ValueError as exc:
                raise AccountServiceError(str(exc)) from exc
            password_hash = hash_dashboard_password(password)
            if is_default:
                # The default account keeps its credentials in the dashboard
                # configuration, so the configuration follows the new password.
                set_dashboard_password_hashes(self.config, password)
                self.config.save_config()

        custom_scopes = account.scopes
        if scopes_provided:
            custom_scopes = normalize_scopes(scopes)

        new_enabled = account.enabled if enabled is None else bool(enabled)
        if is_default and not new_enabled:
            raise AccountServiceError("默认账户不能被禁用")

        updated = await self.db.update_dashboard_account(
            username,
            password_hash=password_hash,
            role=new_role if role is not None else None,
            scopes=custom_scopes,
            scopes_provided=scopes_provided,
            enabled=new_enabled if enabled is not None else None,
        )
        if not updated:
            raise AccountServiceError("账户不存在", 404)

        return {
            "username": updated.username,
            "role": updated.role,
            "scopes": effective_scopes(updated.role, updated.scopes),
            "custom_scopes": updated.scopes,
            "enabled": updated.enabled,
            "is_default": is_default,
            "last_login_at": (
                updated.last_login_at.isoformat() if updated.last_login_at else None
            ),
            "created_at": (
                updated.created_at.isoformat() if updated.created_at else None
            ),
        }

    async def delete_account(
        self,
        username: str,
        *,
        default_username: str = "",
    ) -> bool:
        """Delete a dashboard account.

        Args:
            username: Username of the account to delete.
            default_username: Username of the default account.

        Returns:
            True when the account was removed.

        Raises:
            AccountServiceError: When the request is rejected.
        """
        if username == default_username:
            raise AccountServiceError("默认账户不能被删除")
        account = await self.db.get_dashboard_account(username)
        if not account:
            raise AccountServiceError("账户不存在", 404)
        return await self.db.delete_dashboard_account(username)

    async def verify_password(self, username: str, password: str) -> bool:
        """Check the password of an account.

        Args:
            username: Username of the account.
            password: Plaintext password to check.

        Returns:
            True when the password matches.
        """
        account = await self.db.get_dashboard_account(username)
        if not account:
            return False
        return verify_dashboard_password(account.password_hash, password)
