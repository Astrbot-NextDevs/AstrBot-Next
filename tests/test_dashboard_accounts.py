"""Tests for the multi-account dashboard login and its permission model."""

import pytest

from astrbot.core.db.sqlite import SQLiteDatabase
from astrbot.core.utils.auth_password import (
    hash_dashboard_password,
    hash_md5_dashboard_password,
)
from astrbot.core.utils.dashboard_accounts import (
    ALL_SCOPES,
    ROLE_ADMIN,
    ROLE_MEMBER,
    ROLE_ROOT,
    effective_scopes,
    has_scope,
    normalize_role,
    normalize_scopes,
)
from astrbot.dashboard.services.account_service import (
    AccountService,
    AccountServiceError,
)
from astrbot.dashboard.services.auth_service import AuthService

DEFAULT_PASSWORD = "AstrBotTest2026!"


class FakeConfig(dict):
    """Minimal stand-in for AstrBotConfig."""

    def save_config(self):
        return None


@pytest.fixture
def dashboard_env(tmp_path):
    """Create a database, a configuration and an auth service for the tests."""
    db = SQLiteDatabase(str(tmp_path / "accounts.db"))
    config = FakeConfig({"dashboard": {}})
    config["dashboard"]["username"] = "astrbot"
    config["dashboard"]["pbkdf2_password"] = hash_dashboard_password(DEFAULT_PASSWORD)
    config["dashboard"]["password"] = hash_md5_dashboard_password(DEFAULT_PASSWORD)
    config["dashboard"]["password_storage_upgraded"] = True
    config["dashboard"]["password_change_required"] = False
    config["dashboard"]["jwt_secret"] = "test-jwt-secret-for-the-account-tests"
    return db, config


async def _init_db(db):
    await db.initialize()


def test_role_defaults_follow_the_documented_permissions():
    assert normalize_role("unknown") == ROLE_MEMBER
    assert normalize_role(None) == ROLE_MEMBER
    assert effective_scopes(ROLE_ROOT, None) == ["*"]
    assert effective_scopes(ROLE_ROOT, ["chat"]) == ["*"]
    assert "account" not in effective_scopes(ROLE_ADMIN, None)
    assert effective_scopes(ROLE_MEMBER, None) == ["chat", "data", "persona"]


def test_custom_scopes_replace_the_role_defaults():
    assert normalize_scopes(None) is None
    assert normalize_scopes(["chat", "unknown"]) == ["chat"]
    assert effective_scopes(ROLE_ADMIN, ["chat"]) == ["chat"]
    assert has_scope(effective_scopes(ROLE_MEMBER, ["chat"]), "chat")
    assert not has_scope(effective_scopes(ROLE_MEMBER, ["chat"]), "config")
    assert has_scope(["*"], "anything")


@pytest.mark.asyncio
async def test_default_account_is_seeded_as_root(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)

    account = await service.ensure_default_account()
    assert account is not None
    assert account.username == "astrbot"
    assert account.role == ROLE_ROOT
    assert account.enabled is True
    assert effective_scopes(account.role, account.scopes) == ["*"]


@pytest.mark.asyncio
async def test_default_account_keeps_its_configured_username(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    config["dashboard"]["username"] = "operator"
    service = AuthService(db, config)

    account = await service.ensure_default_account()
    assert account is not None
    assert account.username == "operator"
    assert account.role == ROLE_ROOT


@pytest.mark.asyncio
async def test_login_accepts_every_account_and_rejects_disabled_ones(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)
    accounts = AccountService(db, config)

    await service.ensure_default_account()
    await accounts.create_account(
        username="alice",
        password=DEFAULT_PASSWORD,
        role=ROLE_MEMBER,
    )

    result = await service.login(
        {"username": "alice", "password": DEFAULT_PASSWORD},
        trusted_device_cookie_token="",
    )
    assert result.status == "ok"
    assert result.data["username"] == "alice"
    assert result.data["role"] == ROLE_MEMBER
    assert result.data["scopes"] == ["chat", "data", "persona"]

    await accounts.update_account("alice", enabled=False)
    denied = await service.login(
        {"username": "alice", "password": DEFAULT_PASSWORD},
        trusted_device_cookie_token="",
    )
    assert denied.status == "error"
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_login_falls_back_to_the_configured_password(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)

    # The configuration stays the source of truth for the default account, so a
    # password change outside the dashboard is picked up immediately.
    await service.ensure_default_account()
    config["dashboard"]["pbkdf2_password"] = hash_dashboard_password("AnotherPass123!")
    config["dashboard"]["password"] = hash_md5_dashboard_password("AnotherPass123!")

    result = await service.login(
        {"username": "astrbot", "password": "AnotherPass123!"},
        trusted_device_cookie_token="",
    )
    assert result.status == "ok"
    assert result.data["role"] == ROLE_ROOT


@pytest.mark.asyncio
async def test_account_service_rejects_invalid_accounts(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)
    accounts = AccountService(db, config)
    await service.ensure_default_account()

    with pytest.raises(AccountServiceError):
        await accounts.create_account(
            username="ab",
            password=DEFAULT_PASSWORD,
            role=ROLE_MEMBER,
        )

    with pytest.raises(AccountServiceError):
        await accounts.create_account(
            username="astrbot",
            password=DEFAULT_PASSWORD,
            role=ROLE_MEMBER,
        )

    with pytest.raises(AccountServiceError):
        await accounts.create_account(
            username="weak",
            password="short",
            role=ROLE_MEMBER,
        )

    with pytest.raises(AccountServiceError):
        await accounts.create_account(
            username="root2",
            password=DEFAULT_PASSWORD,
            role=ROLE_ROOT,
        )


@pytest.mark.asyncio
async def test_default_account_cannot_be_demoted_disabled_or_deleted(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)
    accounts = AccountService(db, config)
    await service.ensure_default_account()

    with pytest.raises(AccountServiceError):
        await accounts.update_account(
            "astrbot",
            role=ROLE_ADMIN,
            default_username="astrbot",
        )

    with pytest.raises(AccountServiceError):
        await accounts.update_account(
            "astrbot",
            enabled=False,
            default_username="astrbot",
        )

    with pytest.raises(AccountServiceError):
        await accounts.delete_account("astrbot", default_username="astrbot")


@pytest.mark.asyncio
async def test_custom_scopes_are_stored_and_applied(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)
    accounts = AccountService(db, config)
    await service.ensure_default_account()

    await accounts.create_account(
        username="bob",
        password=DEFAULT_PASSWORD,
        role=ROLE_MEMBER,
        scopes=["chat", "config"],
    )

    listed = {item["username"]: item for item in await accounts.list_accounts("astrbot")}
    assert listed["bob"]["scopes"] == ["chat", "config"]
    assert listed["bob"]["custom_scopes"] == ["chat", "config"]
    assert listed["astrbot"]["is_default"] is True

    result = await service.login(
        {"username": "bob", "password": DEFAULT_PASSWORD},
        trusted_device_cookie_token="",
    )
    assert result.data["scopes"] == ["chat", "config"]


@pytest.mark.asyncio
async def test_account_deletion_removes_the_account(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)
    accounts = AccountService(db, config)
    await service.ensure_default_account()

    await accounts.create_account(
        username="carol",
        password=DEFAULT_PASSWORD,
        role=ROLE_ADMIN,
    )
    assert await accounts.delete_account("carol", default_username="astrbot") is True
    assert await db.get_dashboard_account("carol") is None


@pytest.mark.asyncio
async def test_account_info_reports_the_effective_permissions(dashboard_env):
    db, config = dashboard_env
    await _init_db(db)
    service = AuthService(db, config)
    await service.ensure_default_account()

    info = await service.account_info("astrbot")
    assert info is not None
    assert info["role"] == ROLE_ROOT
    assert info["scopes"] == ["*"]
    assert info["is_default"] is True

    assert await service.account_info("missing") is None


def test_scope_catalog_covers_every_permission():
    assert "account" in ALL_SCOPES
    assert len(set(ALL_SCOPES)) == len(ALL_SCOPES)
