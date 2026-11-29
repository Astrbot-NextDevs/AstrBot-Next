from __future__ import annotations

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

from astrbot import logger
from astrbot.core.config.astrbot_config import AstrBotConfig

OAUTH_STATE_AUDIENCE = "astrbot-dashboard-oauth"
OAUTH_STATE_TTL_SECONDS = 600
OAUTH_HANDOFF_TTL_SECONDS = 120
OAUTH_HTTP_TIMEOUT_SECONDS = 15.0


class OAuthServiceError(Exception):
    """Raised when an OAuth login attempt cannot be completed."""


@dataclass(frozen=True)
class OAuthProviderSpec:
    """Static description of a supported OAuth 2.0 identity provider.

    Attributes:
        id: Stable provider identifier used in URLs and configuration keys.
        label: Human readable provider name shown in the dashboard.
        authorize_url: Default authorization endpoint.
        token_url: Default token endpoint.
        profile_url: Default user profile endpoint.
        default_scopes: Scopes requested when the configuration omits them.
        username_fields: Profile fields inspected, in order, for the account name.
        email_fields: Profile fields inspected, in order, for the account email.
        avatar_fields: Profile fields inspected, in order, for the avatar URL.
        use_pkce: Whether the authorization code flow uses PKCE.
    """

    id: str
    label: str
    authorize_url: str
    token_url: str
    profile_url: str
    default_scopes: tuple[str, ...]
    username_fields: tuple[str, ...]
    email_fields: tuple[str, ...]
    avatar_fields: tuple[str, ...]
    use_pkce: bool = True


BUILTIN_OAUTH_PROVIDERS: dict[str, OAuthProviderSpec] = {
    "github": OAuthProviderSpec(
        id="github",
        label="GitHub",
        authorize_url="https://github.com/login/oauth/authorize",
        token_url="https://github.com/login/oauth/access_token",
        profile_url="https://api.github.com/user",
        default_scopes=("read:user", "user:email"),
        username_fields=("login", "name"),
        email_fields=("email",),
        avatar_fields=("avatar_url",),
    ),
    "google": OAuthProviderSpec(
        id="google",
        label="Google",
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        profile_url="https://openidconnect.googleapis.com/v1/userinfo",
        default_scopes=("openid", "email", "profile"),
        username_fields=("email", "name"),
        email_fields=("email",),
        avatar_fields=("picture",),
    ),
    "discord": OAuthProviderSpec(
        id="discord",
        label="Discord",
        authorize_url="https://discord.com/oauth2/authorize",
        token_url="https://discord.com/api/oauth2/token",
        profile_url="https://discord.com/api/users/@me",
        default_scopes=("identify", "email"),
        username_fields=("global_name", "username"),
        email_fields=("email",),
        avatar_fields=("avatar",),
    ),
    "oidc": OAuthProviderSpec(
        id="oidc",
        label="OpenID Connect",
        authorize_url="",
        token_url="",
        profile_url="",
        default_scopes=("openid", "email", "profile"),
        username_fields=("preferred_username", "email", "name"),
        email_fields=("email",),
        avatar_fields=("picture",),
    ),
}


class OAuthService:
    """Implements the OAuth 2.0 authorization code flow for dashboard login."""

    def __init__(self, config: AstrBotConfig) -> None:
        self.config = config
        self._handoffs: dict[str, tuple[float, dict]] = {}

    @property
    def oauth_config(self) -> dict:
        """Return the raw OAuth configuration block of the dashboard."""
        raw = self.config["dashboard"].get("oauth", {})
        return raw if isinstance(raw, dict) else {}

    def is_enabled(self) -> bool:
        """Return whether OAuth login is globally enabled."""
        return bool(self.oauth_config.get("enable", False))

    def _provider_settings(self, provider_id: str) -> dict:
        """Return the configuration of a single provider.

        Args:
            provider_id: Identifier of the provider.

        Returns:
            The provider configuration block, or an empty mapping when the
            provider is not configured.
        """
        providers = self.oauth_config.get("providers", {})
        if not isinstance(providers, dict):
            return {}
        settings = providers.get(provider_id)
        return settings if isinstance(settings, dict) else {}

    def _spec(self, provider_id: str) -> OAuthProviderSpec:
        """Return the static specification of a provider.

        Args:
            provider_id: Identifier of the provider.

        Returns:
            The matching provider specification.

        Raises:
            OAuthServiceError: When the provider is not supported.
        """
        spec = BUILTIN_OAUTH_PROVIDERS.get(provider_id)
        if spec is None:
            raise OAuthServiceError(f"Unsupported OAuth provider: {provider_id}")
        return spec

    def _jwt_secret(self) -> str:
        """Return the signing secret used for the OAuth state token.

        Returns:
            The dashboard JWT secret.

        Raises:
            OAuthServiceError: When the dashboard JWT secret is not configured.
        """
        secret = str(self.config["dashboard"].get("jwt_secret", "") or "")
        if not secret:
            raise OAuthServiceError("JWT secret is not set in the cmd_config.")
        return secret

    def list_providers(self) -> list[dict]:
        """List the providers that are ready to be used for dashboard login.

        Returns:
            A list of provider descriptors with their identifier, label and the
            dashboard endpoint that starts the authorization flow.
        """
        if not self.is_enabled():
            return []

        providers: list[dict] = []
        for provider_id, spec in BUILTIN_OAUTH_PROVIDERS.items():
            settings = self._provider_settings(provider_id)
            if not settings.get("enable", False):
                continue
            if not str(settings.get("client_id", "") or "").strip():
                continue
            providers.append(
                {
                    "id": provider_id,
                    "label": str(settings.get("label", "") or spec.label),
                    "authorize_url": f"/api/v1/auth/oauth/{provider_id}/authorize",
                }
            )
        return providers

    def resolve_redirect_uri(self, provider_id: str, default_uri: str) -> str:
        """Resolve the callback URL registered with the provider.

        Args:
            provider_id: Identifier of the provider.
            default_uri: Callback URL derived from the incoming request.

        Returns:
            The configured callback URL, or the derived one when unset.
        """
        configured = str(
            self._provider_settings(provider_id).get("redirect_uri", "") or ""
        ).strip()
        return configured or default_uri

    def _resolve_endpoint(self, provider_id: str, field: str) -> str:
        """Resolve an endpoint URL of a provider.

        Args:
            provider_id: Identifier of the provider.
            field: Either ``authorize_url``, ``token_url`` or ``profile_url``.

        Returns:
            The configured URL, falling back to the provider default.

        Raises:
            OAuthServiceError: When the endpoint is not configured.
        """
        settings = self._provider_settings(provider_id)
        configured = str(settings.get(field, "") or "").strip()
        if configured:
            return configured
        default = getattr(self._spec(provider_id), field)
        if not default:
            raise OAuthServiceError(
                f"OAuth provider {provider_id} is missing the {field} setting."
            )
        return default

    @staticmethod
    def _pkce_pair() -> tuple[str, str]:
        """Generate a PKCE code verifier and its S256 challenge.

        Returns:
            A tuple of the code verifier and the code challenge.
        """
        verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        return verifier, challenge

    def _sign_state(
        self,
        provider_id: str,
        redirect: str,
        verifier: str,
        code_challenge: str,
    ) -> str:
        """Sign the OAuth state parameter.

        Args:
            provider_id: Identifier of the provider.
            redirect: Relative path the dashboard returns to after login.
            verifier: PKCE code verifier carried through the round trip.
            code_challenge: PKCE code challenge sent to the provider.

        Returns:
            A signed state token.
        """
        payload = {
            "aud": OAUTH_STATE_AUDIENCE,
            "provider": provider_id,
            "nonce": secrets.token_urlsafe(16),
            "redirect": redirect,
            "verifier": verifier,
            "challenge": code_challenge,
            "exp": int(time.time()) + OAUTH_STATE_TTL_SECONDS,
        }
        return jwt.encode(payload, self._jwt_secret(), algorithm="HS256")

    def _verify_state(self, state: str, provider_id: str) -> dict:
        """Validate the OAuth state parameter.

        Args:
            state: The state value returned by the provider.
            provider_id: Identifier of the provider handling the callback.

        Returns:
            The decoded state payload.

        Raises:
            OAuthServiceError: When the state is invalid or expired.
        """
        try:
            payload = jwt.decode(
                state,
                self._jwt_secret(),
                algorithms=["HS256"],
                audience=OAUTH_STATE_AUDIENCE,
            )
        except jwt.InvalidTokenError as exc:
            raise OAuthServiceError("Invalid or expired OAuth state") from exc
        if payload.get("provider") != provider_id:
            raise OAuthServiceError("OAuth state does not match the provider")
        return payload

    def build_authorize_url(
        self,
        provider_id: str,
        redirect_uri: str,
        redirect_path: str,
    ) -> str:
        """Build the provider authorization URL that starts the login flow.

        Args:
            provider_id: Identifier of the provider.
            redirect_uri: Absolute callback URL registered with the provider.
            redirect_path: Relative dashboard path to return to after login.

        Returns:
            The authorization URL the browser should be redirected to.

        Raises:
            OAuthServiceError: When the provider is disabled or misconfigured.
        """
        settings = self._provider_settings(provider_id)
        if not settings.get("enable", False):
            raise OAuthServiceError(f"OAuth provider {provider_id} is not enabled.")

        client_id = str(settings.get("client_id", "") or "").strip()
        if not client_id:
            raise OAuthServiceError(
                f"OAuth provider {provider_id} is missing the client_id setting."
            )

        spec = self._spec(provider_id)
        verifier, challenge = self._pkce_pair()
        state = self._sign_state(provider_id, redirect_path, verifier, challenge)

        scopes = settings.get("scopes")
        scope_list = (
            [str(scope).strip() for scope in scopes if str(scope).strip()]
            if isinstance(scopes, list) and scopes
            else list(spec.default_scopes)
        )

        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
        if scope_list:
            params["scope"] = " ".join(scope_list)
        if spec.use_pkce:
            params["code_challenge"] = challenge
            params["code_challenge_method"] = "S256"
        if provider_id == "github":
            params["allow_signup"] = "false"

        base_url = self._resolve_endpoint(provider_id, "authorize_url")
        return f"{base_url}?{urlencode(params)}"

    async def _exchange_code(
        self,
        provider_id: str,
        code: str,
        redirect_uri: str,
        verifier: str,
    ) -> str:
        """Exchange an authorization code for an access token.

        Args:
            provider_id: Identifier of the provider.
            code: Authorization code returned by the provider.
            redirect_uri: The callback URL used in the authorization request.
            verifier: PKCE code verifier generated for the flow.

        Returns:
            The provider access token.

        Raises:
            OAuthServiceError: When the provider rejects the exchange.
        """
        settings = self._provider_settings(provider_id)
        client_id = str(settings.get("client_id", "") or "").strip()
        client_secret = str(settings.get("client_secret", "") or "").strip()
        token_url = self._resolve_endpoint(provider_id, "token_url")

        data = {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
        if verifier:
            data["code_verifier"] = verifier

        try:
            async with httpx.AsyncClient(timeout=OAUTH_HTTP_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    token_url,
                    data=data,
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise OAuthServiceError(
                f"Failed to reach the {provider_id} token endpoint"
            ) from exc

        if response.status_code >= 400:
            raise OAuthServiceError(
                f"The {provider_id} provider rejected the authorization code"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise OAuthServiceError(
                f"The {provider_id} provider returned an unexpected token response"
            ) from exc

        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token.strip():
            raise OAuthServiceError(
                f"The {provider_id} provider did not return an access token"
            )
        return access_token.strip()

    async def _fetch_profile(self, provider_id: str, access_token: str) -> dict:
        """Fetch the user profile of the authenticated account.

        Args:
            provider_id: Identifier of the provider.
            access_token: Access token issued by the provider.

        Returns:
            The decoded profile payload.

        Raises:
            OAuthServiceError: When the profile cannot be retrieved.
        """
        profile_url = self._resolve_endpoint(provider_id, "profile_url")
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "User-Agent": "AstrBot",
        }

        try:
            async with httpx.AsyncClient(timeout=OAUTH_HTTP_TIMEOUT_SECONDS) as client:
                response = await client.get(profile_url, headers=headers)
        except httpx.HTTPError as exc:
            raise OAuthServiceError(
                f"Failed to reach the {provider_id} profile endpoint"
            ) from exc

        if response.status_code >= 400:
            raise OAuthServiceError(
                f"The {provider_id} provider rejected the access token"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise OAuthServiceError(
                f"The {provider_id} provider returned an unexpected profile"
            ) from exc

        if not isinstance(payload, dict):
            raise OAuthServiceError(
                f"The {provider_id} provider returned an unexpected profile"
            )
        return payload

    @staticmethod
    def _first_field(profile: dict, fields: tuple[str, ...]) -> str:
        """Return the first non-empty string value among the given fields.

        Args:
            profile: The provider profile payload.
            fields: The field names to inspect, in priority order.

        Returns:
            The first non-empty value, or an empty string.
        """
        for field in fields:
            value = profile.get(field)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    def _is_allowed(self, provider_id: str, username: str, email: str) -> bool:
        """Check whether an identity may sign in.

        Args:
            provider_id: Identifier of the provider.
            username: Account name reported by the provider.
            email: Email address reported by the provider.

        Returns:
            True when the identity is allowed to sign in.
        """
        settings = self._provider_settings(provider_id)
        allowed_users = [
            str(item).strip().lower()
            for item in settings.get("allowed_users", []) or []
            if str(item).strip()
        ]
        allowed_emails = [
            str(item).strip().lower()
            for item in settings.get("allowed_emails", []) or []
            if str(item).strip()
        ]

        if allowed_users or allowed_emails:
            if username and username.lower() in allowed_users:
                return True
            if email and email.lower() in allowed_emails:
                return True
            return False

        return bool(self.oauth_config.get("allow_any_account", False))

    def create_handoff(self, payload: dict) -> str:
        """Store a pending session and return its one-time identifier.

        Args:
            payload: The session details handed back to the dashboard.

        Returns:
            A single-use identifier that redeems the payload.
        """
        now = time.time()
        expired = [
            key for key, (expires_at, _) in self._handoffs.items() if expires_at < now
        ]
        for key in expired:
            del self._handoffs[key]

        handoff = secrets.token_urlsafe(24)
        self._handoffs[handoff] = (now + OAUTH_HANDOFF_TTL_SECONDS, payload)
        return handoff

    def consume_handoff(self, handoff: str) -> dict | None:
        """Redeem a one-time identifier and return its payload.

        Args:
            handoff: The identifier returned by ``create_handoff``.

        Returns:
            The stored payload, or None when the identifier is unknown or
            expired.
        """
        entry = self._handoffs.pop(handoff, None)
        if entry is None:
            return None
        expires_at, payload = entry
        if expires_at < time.time():
            return None
        return payload

    async def complete_login(
        self,
        provider_id: str,
        code: str,
        state: str,
        redirect_uri: str,
    ) -> dict:
        """Complete an OAuth authorization code flow.

        Args:
            provider_id: Identifier of the provider.
            code: Authorization code returned by the provider.
            state: State value returned by the provider.
            redirect_uri: The callback URL used in the authorization request.

        Returns:
            A mapping with the resolved dashboard username and the identity
            details reported by the provider.

        Raises:
            OAuthServiceError: When the flow cannot be completed.
        """
        state_payload = self._verify_state(state, provider_id)
        verifier = str(state_payload.get("verifier", "") or "")

        access_token = await self._exchange_code(
            provider_id,
            code,
            redirect_uri,
            verifier,
        )
        profile = await self._fetch_profile(provider_id, access_token)

        spec = self._spec(provider_id)
        username = self._first_field(profile, spec.username_fields)
        email = self._first_field(profile, spec.email_fields)
        avatar = self._first_field(profile, spec.avatar_fields)

        if not self._is_allowed(provider_id, username, email):
            logger.warning(
                "Rejected an OAuth login for provider %s: the account is not allowed.",
                provider_id,
            )
            raise OAuthServiceError("This account is not allowed to sign in.")

        dashboard_username = str(self.config["dashboard"].get("username", "") or "")
        if not dashboard_username:
            raise OAuthServiceError("The dashboard account is not configured yet.")

        return {
            "username": dashboard_username,
            "provider": provider_id,
            "provider_username": username,
            "email": email,
            "avatar": avatar,
            "redirect": str(state_payload.get("redirect", "") or ""),
        }
