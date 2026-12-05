from __future__ import annotations

import asyncio
import datetime
import os
from dataclasses import dataclass

import jwt
import pyotp

from astrbot import logger
from astrbot.core import DEMO_MODE
from astrbot.core.config.astrbot_config import AstrBotConfig
from astrbot.core.db import BaseDatabase
from astrbot.core.desktop_runtime import (
    is_desktop_session_auth_enabled,
    is_loopback_client_host,
    verify_desktop_session_secret,
)
from astrbot.core.utils.auth_password import (
    hash_dashboard_password,
    is_default_dashboard_password,
    is_md5_dashboard_password,
    validate_dashboard_password,
    verify_dashboard_password,
)
from astrbot.core.utils.dashboard_accounts import (
    ROLE_ROOT,
    effective_scopes,
)
from astrbot.core.utils.totp import (
    TOTP_TRUSTED_DEVICE_COOKIE_NAME as _TOTP_TRUSTED_DEVICE_COOKIE_NAME,
)
from astrbot.core.utils.totp import (
    TOTP_TRUSTED_DEVICE_MAX_AGE as _TOTP_TRUSTED_DEVICE_MAX_AGE,
)
from astrbot.core.utils.totp import (
    TwoFactorCodeType,
    consume_configured_totp_code,
    consume_rotation_verified,
    consume_totp_code,
    generate_recovery_code,
    is_totp_enabled,
    is_totp_trusted_device_valid,
    issue_totp_trusted_device,
    revoke_user_trusted_devices,
    set_pending_totp_secret,
    set_rotation_verified,
    verify_configured_2fa_code,
)
from astrbot.dashboard.password_state import (
    get_dashboard_password_hash,
    is_password_change_required,
    is_password_storage_upgraded,
    set_dashboard_password_hashes,
    set_password_change_required,
    set_password_storage_upgraded,
)

CHAT_ADMIN_SCOPE = "chat:admin"
CONFIG_EDIT_ADMIN_SCOPE = "config:edit_admin"

DASHBOARD_JWT_COOKIE_NAME = "astrbot_dashboard_jwt"
DASHBOARD_JWT_COOKIE_MAX_AGE = 7 * 24 * 60 * 60
SKIP_DEFAULT_PASSWORD_AUTH_ENV = "ASTRBOT_DASHBOARD_SKIP_DEFAULT_PASSWORD_AUTH"
SKIP_DEFAULT_PASSWORD_AUTH_ENV_OLD = "DASHBOARD_SKIP_DEFAULT_PASSWORD_AUTH"
LOCAL_DASHBOARD_HOSTS = {"127.0.0.1", "localhost", "::1"}
DEFAULT_PASSWORD_LOGIN_FAILURE_MESSAGE = (
    "Login failed. If this is your first time using AstrBot, the old default "
    "astrbot password has been replaced by a random strong password printed in "
    "the startup logs. Check the initial password in the logs and try again. "
    "Learn more: https://docs.astrbot.app/en/faq.html\n\n"
    "登录失败。如果您是初次使用，旧版默认 astrbot 密码已改为启动日志中输出的"
    "随机强密码。请使用日志中提供的的初始密码来登录。了解更多："
    "https://docs.astrbot.app/faq.html"
)
MD5_PASSWORD_LOGIN_FAILURE_MESSAGE = (
    "Incorrect username or password. If you cannot log in after upgrading "
    "AstrBot even though the password is correct, see "
    "https://docs.astrbot.app/en/faq.html\n\n"
    "用户名或密码错误。如果你在升级 AstrBot 后遇到了密码正确但无法登录的情况，"
    "请参考 https://docs.astrbot.app/faq.html"
)
TOTP_TRUSTED_DEVICE_COOKIE_NAME = _TOTP_TRUSTED_DEVICE_COOKIE_NAME
TOTP_TRUSTED_DEVICE_MAX_AGE = _TOTP_TRUSTED_DEVICE_MAX_AGE


@dataclass
class AuthServiceResult:
    status: str = "ok"
    data: dict | None = None
    message: str | None = None
    status_code: int = 200
    jwt_token: str | None = None
    trusted_device_token: str | None = None


class AuthService:
    def __init__(
        self,
        db: BaseDatabase,
        config: AstrBotConfig,
        *,
        demo_mode: bool = DEMO_MODE,
    ) -> None:
        self.db = db
        self.config = config
        self.demo_mode = demo_mode

    async def setup_status(self) -> AuthServiceResult:
        if is_desktop_session_auth_enabled():
            return AuthServiceResult(
                data={
                    "setup_required": False,
                    "skip_default_password_auth": False,
                    "password_upgrade_required": False,
                }
            )
        return AuthServiceResult(
            data={
                "setup_required": await self.is_setup_required(),
                "skip_default_password_auth": self.can_skip_default_password_auth(),
                "password_upgrade_required": not await is_password_storage_upgraded(
                    self.db,
                    self.config,
                ),
            }
        )

    async def ensure_default_account(self):
        """Create the default root account from the stored dashboard configuration.

        The dashboard originally supported a single account that lived in the
        configuration file. The account is mirrored into the account table on
        first use so that the remaining accounts can be managed next to it.

        Returns:
            The default account, or None when no username is configured.
        """
        username = str(self.config["dashboard"].get("username", "") or "").strip()
        if not username:
            return None

        storage_upgraded = await is_password_storage_upgraded(self.db, self.config)
        password_hash = get_dashboard_password_hash(
            self.config, upgraded=storage_upgraded
        )

        account = await self.db.get_dashboard_account(username)
        if account:
            # The configuration stays the source of truth for the default
            # account, so the mirrored hash follows it.
            if password_hash and account.password_hash != password_hash:
                await self.db.update_dashboard_account(
                    username,
                    password_hash=password_hash,
                )
                account = await self.db.get_dashboard_account(username)
            return account

        if not password_hash:
            return None

        return await self.db.create_dashboard_account(
            username=username,
            password_hash=password_hash,
            role=ROLE_ROOT,
            scopes=None,
        )

    async def default_account_username(self) -> str:
        """Return the username of the default account."""
        return str(self.config["dashboard"].get("username", "") or "").strip()

    async def account_password_hash(self, account) -> str:
        """Return the password hash that authenticates an account.

        The default account keeps its credentials in the dashboard
        configuration, so the configuration stays the source of truth for it.
        Every other account is authenticated against its own stored hash.

        Args:
            account: The account to authenticate.

        Returns:
            The password hash of the account.
        """
        if account.username == await self.default_account_username():
            storage_upgraded = await is_password_storage_upgraded(self.db, self.config)
            return get_dashboard_password_hash(self.config, upgraded=storage_upgraded)
        return account.password_hash

    async def account_info(self, username: str) -> dict | None:
        """Return the public information of an account.

        Args:
            username: Username of the account.

        Returns:
            A mapping describing the account, or None when it does not exist.
        """
        account = await self.db.get_dashboard_account(username)
        if not account:
            return None
        return {
            "username": account.username,
            "role": account.role,
            "scopes": effective_scopes(account.role, account.scopes),
            "custom_scopes": account.scopes,
            "enabled": account.enabled,
            "is_default": account.username == await self.default_account_username(),
            "last_login_at": (
                account.last_login_at.isoformat() if account.last_login_at else None
            ),
            "created_at": account.created_at.isoformat()
            if account.created_at
            else None,
        }

    async def resolve_oauth_account(
        self,
        provider_username: str,
        fallback_username: str,
    ) -> str:
        """Map an OAuth identity to the dashboard account it signs in with.

        An identity that matches the username of an enabled account signs in
        as that account. Every other identity falls back to the default
        account, which keeps the single-account behaviour of earlier releases.

        Args:
            provider_username: Account name reported by the OAuth provider.
            fallback_username: Username of the default account.

        Returns:
            The username of the account to sign in with.
        """
        candidate = str(provider_username or "").strip()
        if candidate:
            account = await self.db.get_dashboard_account(candidate)
            if account and account.enabled:
                return account.username
        return fallback_username

    async def desktop_session(
        self,
        provided_secret: str | None,
        client_host: str | None,
    ) -> AuthServiceResult:
        if not is_desktop_session_auth_enabled() or not is_loopback_client_host(
            client_host
        ):
            return self.error("Not found", status_code=404)
        if not verify_desktop_session_secret(provided_secret, client_host):
            return self.error("Invalid desktop session", status_code=401)

        await self.ensure_default_account()
        username = self.config["dashboard"]["username"]
        token = self.generate_jwt(username, auth_source="desktop")
        account = await self.db.get_dashboard_account(username)
        return AuthServiceResult(
            data={
                "token": token,
                "username": username,
                "role": account.role if account else ROLE_ROOT,
                "scopes": (
                    effective_scopes(account.role, account.scopes)
                    if account
                    else effective_scopes(ROLE_ROOT, None)
                ),
                "change_pwd_hint": False,
                "md5_pwd_hint": False,
                "password_upgrade_required": False,
            },
            jwt_token=token,
        )

    async def totp_setup(self, post_data: object) -> AuthServiceResult:
        if isinstance(post_data, dict) and post_data.get("secret"):
            secret = post_data["secret"]
            code = post_data.get("code")
            if not isinstance(secret, str) or not secret.strip():
                return self.error("Invalid request payload")

            if not isinstance(code, str) or not code.strip():
                return self.error("TOTP 验证码是必需的")
            if not await consume_totp_code(secret, code):
                return self.error("TOTP 验证码无效")

            if is_totp_enabled(self.config) and not consume_rotation_verified():
                return self.error("需要先验证当前 TOTP")

            set_pending_totp_secret(secret)
            recovery_code, recovery_code_hash = generate_recovery_code()
            return AuthServiceResult(
                data={
                    "recovery_code": recovery_code,
                    "recovery_code_hash": recovery_code_hash,
                },
                message="TOTP verified",
            )

        if is_totp_enabled(self.config):
            if not isinstance(post_data, dict):
                return self.error("Invalid request payload")

            set_rotation_verified(False)

            code = post_data.get("code")
            if isinstance(code, str) and code.strip():
                if await consume_configured_totp_code(self.config, code):
                    set_rotation_verified(True)
                    return AuthServiceResult(data={"secret": pyotp.random_base32()})
                return self.error("当前 TOTP 验证码无效")

            return self.error("需要提供 TOTP 验证码或新密钥")

        return AuthServiceResult(data={"secret": pyotp.random_base32()})

    async def totp_recovery(self) -> AuthServiceResult:
        recovery_code, recovery_code_hash = generate_recovery_code()
        return AuthServiceResult(
            data={
                "recovery_code": recovery_code,
                "recovery_code_hash": recovery_code_hash,
            }
        )

    async def setup(self, post_data: object) -> AuthServiceResult:
        if not self.can_skip_default_password_auth():
            return self.error("Setup without password is not enabled")
        if not await self.is_setup_required():
            return self.error("Setup is not required")

        return await self.complete_setup(post_data)

    async def setup_authenticated(
        self,
        post_data: object,
        authenticated_username,
    ) -> AuthServiceResult:
        if not await self.is_setup_required():
            return self.error("Setup is not required")
        if not isinstance(authenticated_username, str):
            return self.error("未授权")

        return await self.complete_setup(post_data)

    async def complete_setup(self, post_data: object) -> AuthServiceResult:
        if not isinstance(post_data, dict):
            return self.error("Invalid request payload")

        new_username = post_data.get("username")
        new_password = post_data.get("password")
        confirm_password = post_data.get("confirm_password")
        if not isinstance(new_username, str) or len(new_username.strip()) < 3:
            return self.error("用户名长度至少3位")
        if not isinstance(new_password, str):
            return self.error("新密码无效")
        if not isinstance(confirm_password, str) or confirm_password != new_password:
            return self.error("两次输入的新密码不一致")

        try:
            validate_dashboard_password(new_password)
        except ValueError as exc:
            return self.error(str(exc))

        username = new_username.strip()
        self.config["dashboard"]["username"] = username
        set_dashboard_password_hashes(self.config, new_password)
        await set_password_storage_upgraded(self.db, self.config, True)
        await set_password_change_required(self.db, self.config, False)
        self.config.save_config()
        await self.store_default_account(username, new_password)

        token = self.generate_jwt(username)
        return AuthServiceResult(
            data={
                "token": token,
                "username": username,
                "role": ROLE_ROOT,
                "scopes": effective_scopes(ROLE_ROOT, None),
                "change_pwd_hint": False,
                "md5_pwd_hint": False,
                "password_upgrade_required": False,
            },
            message="Setup completed successfully",
            jwt_token=token,
        )

    async def store_default_account(self, username: str, raw_password: str) -> None:
        """Persist the default account with the given credentials.

        Args:
            username: Username of the default account.
            raw_password: Plaintext password of the default account.
        """
        password_hash = hash_dashboard_password(raw_password)
        account = await self.db.get_dashboard_account(username)
        if account:
            await self.db.update_dashboard_account(
                username,
                password_hash=password_hash,
                role=ROLE_ROOT,
            )
            return
        await self.db.create_dashboard_account(
            username=username,
            password_hash=password_hash,
            role=ROLE_ROOT,
            scopes=None,
        )

    async def login(
        self,
        post_data: object,
        *,
        trusted_device_cookie_token: str,
    ) -> AuthServiceResult:
        await self.ensure_default_account()

        req_username = (
            post_data.get("username") if isinstance(post_data, dict) else None
        )
        req_password = (
            post_data.get("password") if isinstance(post_data, dict) else None
        )
        totp_code = post_data.get("code") if isinstance(post_data, dict) else None
        trust_device_flag = (
            post_data.get("trust_device_flag") is True
            if isinstance(post_data, dict)
            else False
        )
        if not isinstance(req_username, str) or not isinstance(req_password, str):
            return self.error("Invalid request payload")

        account = await self.db.get_dashboard_account(req_username)
        default_username = await self.default_account_username()
        is_default_account = (
            account is not None and account.username == default_username
        )

        if account is not None and not account.enabled:
            return self.error("该账户已被禁用", status_code=403)

        password_hash = (
            await self.account_password_hash(account) if account is not None else ""
        )
        login_verified = account is not None and verify_dashboard_password(
            password_hash,
            req_password,
        )

        if not login_verified:
            await asyncio.sleep(3)
            if is_default_account:
                if req_password == "astrbot":
                    return self.error(DEFAULT_PASSWORD_LOGIN_FAILURE_MESSAGE)
                if is_md5_dashboard_password(password_hash):
                    return self.error(MD5_PASSWORD_LOGIN_FAILURE_MESSAGE)
            return self.error("用户名或密码错误", status_code=401)

        totp_verified = False

        if is_totp_enabled(self.config):
            if not await is_totp_trusted_device_valid(
                self.config,
                self.db,
                trusted_device_cookie_token,
            ):
                if not isinstance(totp_code, str) or not totp_code.strip():
                    return self.error(
                        "需要 TOTP 验证",
                        data={"totp_required": True},
                        status_code=401,
                    )
                verified_type = await verify_configured_2fa_code(
                    self.config,
                    totp_code,
                    allow_recovery=True,
                )
                if verified_type is TwoFactorCodeType.TOTP:
                    totp_verified = True
                elif verified_type is TwoFactorCodeType.RECOVERY:
                    self.config["dashboard"]["totp"] = {
                        "enable": False,
                        "secret": "",
                        "recovery_code_hash": "",
                    }
                    await revoke_user_trusted_devices(self.db)
                    self.config.save_config()
                elif len(totp_code) == 6 and totp_code.isdigit():
                    return self.error("TOTP 验证码无效", status_code=401)
                else:
                    return self.error("恢复码无效", status_code=401)

        change_pwd_hint = False
        md5_pwd_hint = False
        storage_upgraded = await is_password_storage_upgraded(self.db, self.config)
        password_change_required = await is_password_change_required(
            self.db,
            self.config,
        )
        if is_default_account:
            md5_pwd_hint = is_md5_dashboard_password(password_hash)
            if (
                storage_upgraded
                and default_username == "astrbot"
                and is_default_dashboard_password(account.password_hash)
                and not self.demo_mode
            ):
                change_pwd_hint = True
                md5_pwd_hint = True
                logger.warning("为了保证安全，请尽快修改默认密码。")
            if password_change_required and not self.demo_mode:
                change_pwd_hint = True

        await self.db.touch_dashboard_account_login(account.username)
        token = self.generate_jwt(account.username)
        result = AuthServiceResult(
            data={
                "token": token,
                "username": account.username,
                "role": account.role,
                "scopes": effective_scopes(account.role, account.scopes),
                "change_pwd_hint": change_pwd_hint,
                "md5_pwd_hint": md5_pwd_hint,
                "password_upgrade_required": not storage_upgraded,
            },
            jwt_token=token,
        )

        if totp_verified and trust_device_flag:
            result.trusted_device_token = await issue_totp_trusted_device(
                self.config,
                self.db,
            )
        return result

    async def edit_account(
        self, post_data: object, *, username: str
    ) -> AuthServiceResult:
        """Update the credentials of the signed-in account.

        Args:
            post_data: Payload holding the current and the new credentials.
            username: Username of the signed-in account.

        Returns:
            The result of the update.
        """
        if self.demo_mode:
            return self.error("You are not permitted to do this operation in demo mode")
        if not isinstance(post_data, dict):
            return self.error("Invalid request payload")

        account = await self.db.get_dashboard_account(username)
        if not account:
            return self.error("账户不存在", status_code=404)

        req_password = post_data.get("password")
        if not isinstance(req_password, str):
            return self.error("Invalid request payload")

        if not verify_dashboard_password(
            await self.account_password_hash(account), req_password
        ):
            return self.error("原密码错误")

        new_pwd = post_data.get("new_password", None)
        new_username = post_data.get("new_username", None)
        default_username = await self.default_account_username()
        is_default_account = account.username == default_username
        storage_upgraded = await is_password_storage_upgraded(self.db, self.config)
        password_change_required = await is_password_change_required(
            self.db,
            self.config,
        )
        if (
            is_default_account
            and (not storage_upgraded or password_change_required)
            and not new_pwd
        ):
            return self.error("请设置新密码以完成安全升级")
        if not new_pwd and not new_username:
            return self.error("新用户名和新密码不能同时为空")

        username_to_save = None
        if new_username is not None and new_username != "":
            if not isinstance(new_username, str) or len(new_username.strip()) < 3:
                return self.error("用户名长度至少3位")
            username_to_save = new_username.strip()
            if username_to_save != account.username:
                if await self.db.get_dashboard_account(username_to_save):
                    return self.error("该用户名已被占用")

        password_hash = None
        if new_pwd:
            if not isinstance(new_pwd, str):
                return self.error("新密码无效")
            confirm_pwd = post_data.get("confirm_password", None)
            if not isinstance(confirm_pwd, str) or confirm_pwd != new_pwd:
                return self.error("两次输入的新密码不一致")
            try:
                validate_dashboard_password(new_pwd)
            except ValueError as exc:
                return self.error(str(exc))
            password_hash = hash_dashboard_password(new_pwd)
            if is_default_account:
                set_dashboard_password_hashes(self.config, new_pwd)
                await set_password_storage_upgraded(self.db, self.config, True)
                await set_password_change_required(self.db, self.config, False)
                if is_totp_enabled(self.config):
                    await revoke_user_trusted_devices(self.db)

        if username_to_save and username_to_save != account.username:
            await self.db.delete_dashboard_account(account.username)
            account = await self.db.create_dashboard_account(
                username=username_to_save,
                password_hash=password_hash or account.password_hash,
                role=account.role,
                scopes=account.scopes,
                enabled=account.enabled,
            )

        if password_hash:
            await self.db.update_dashboard_account(
                account.username,
                password_hash=password_hash,
            )

        if is_default_account:
            if username_to_save:
                self.config["dashboard"]["username"] = username_to_save
            self.config.save_config()

        return AuthServiceResult(message="Updated account successfully")

    def generate_jwt(self, username: str, *, auth_source: str = "password"):
        payload = {
            "username": username,
            "exp": datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(days=7),
        }
        if auth_source != "password":
            payload["auth_source"] = auth_source
        jwt_token = self.config["dashboard"].get("jwt_secret", None)
        if not jwt_token:
            raise ValueError("JWT secret is not set in the cmd_config.")
        return jwt.encode(payload, jwt_token, algorithm="HS256")

    async def is_setup_required(self) -> bool:
        if self.demo_mode:
            return False

        dashboard_config = self.config["dashboard"]
        password_change_required = await is_password_change_required(
            self.db,
            self.config,
        )
        if password_change_required:
            return True

        storage_upgraded = await is_password_storage_upgraded(self.db, self.config)
        if not storage_upgraded:
            return False

        return dashboard_config.get(
            "username"
        ) == "astrbot" and is_default_dashboard_password(
            dashboard_config.get("pbkdf2_password", "")
        )

    def can_skip_default_password_auth(self) -> bool:
        if not self.env_flag_enabled(SKIP_DEFAULT_PASSWORD_AUTH_ENV):
            return False
        host = (
            os.environ.get("DASHBOARD_HOST")
            or os.environ.get("ASTRBOT_DASHBOARD_HOST")
            or self.config["dashboard"].get("host", "")
        )
        return str(host).strip().lower() in LOCAL_DASHBOARD_HOSTS

    @staticmethod
    def env_flag_enabled(name: str) -> bool:
        value = os.environ.get(name)
        if value is None and name == SKIP_DEFAULT_PASSWORD_AUTH_ENV:
            value = os.environ.get(SKIP_DEFAULT_PASSWORD_AUTH_ENV_OLD)
        return str(value or "").strip().lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def error(
        message: str,
        *,
        data: dict | None = None,
        status_code: int = 200,
    ) -> AuthServiceResult:
        return AuthServiceResult(
            status="error",
            data=data,
            message=message,
            status_code=status_code,
        )
