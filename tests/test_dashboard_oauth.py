import asyncio
import re
from urllib.parse import parse_qs, urlparse

import httpx as real_httpx
import pytest
import pytest_asyncio

from astrbot.core import LogBroker
from astrbot.core.core_lifecycle import AstrBotCoreLifecycle
from astrbot.core.db.sqlite import SQLiteDatabase
from astrbot.dashboard.asgi_runtime import FastAPIAppAdapter
from astrbot.dashboard.server import AstrBotDashboard
from astrbot.dashboard.services import oauth_service as oauth_service_module

HANDOFF_PATTERN = re.compile(r"handoff=([A-Za-z0-9_\-]+)")


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self) -> dict:
        return self._payload


class _FakeAsyncClient:
    """Stand-in for httpx.AsyncClient that answers the OAuth provider endpoints."""

    profile_payload = {"login": "octocat", "email": "octocat@example.com"}

    def __init__(self, *args, **kwargs) -> None:
        pass

    async def __aenter__(self) -> "_FakeAsyncClient":
        return self

    async def __aexit__(self, *args) -> bool:
        return False

    async def post(self, url: str, data=None, headers=None) -> _FakeResponse:
        return _FakeResponse({"access_token": "test-access-token"})

    async def get(self, url: str, headers=None) -> _FakeResponse:
        return _FakeResponse(dict(self.profile_payload))


class _FakeHttpx:
    """Stands in for the httpx module inside the OAuth service only."""

    HTTPError = real_httpx.HTTPError
    AsyncClient = _FakeAsyncClient


@pytest_asyncio.fixture(scope="module")
async def core_lifecycle_td(tmp_path_factory, dashboard_test_config):
    tmp_db_path = tmp_path_factory.mktemp("data") / "test_data_oauth.db"
    db = SQLiteDatabase(str(tmp_db_path))
    log_broker = LogBroker()
    core_lifecycle = AstrBotCoreLifecycle(log_broker, db)
    core_lifecycle.astrbot_config = dashboard_test_config
    await core_lifecycle.initialize()
    try:
        yield core_lifecycle
    finally:
        try:
            stop_result = core_lifecycle.stop()
            if asyncio.iscoroutine(stop_result):
                await stop_result
        except Exception:
            pass


@pytest.fixture(scope="module")
def app(core_lifecycle_td: AstrBotCoreLifecycle):
    shutdown_event = asyncio.Event()
    server = AstrBotDashboard(core_lifecycle_td, core_lifecycle_td.db, shutdown_event)
    return server.app


def _enable_oauth(core_lifecycle: AstrBotCoreLifecycle, **overrides) -> None:
    """Enable OAuth with a single GitHub provider for the test dashboard."""
    providers = {
        "github": {
            "enable": True,
            "client_id": "test-client-id",
            "client_secret": "test-client-secret",
            "redirect_uri": "",
            "scopes": ["read:user", "user:email"],
            "allowed_users": ["octocat"],
            "allowed_emails": [],
        }
    }
    providers["github"].update(overrides.pop("github", {}))
    core_lifecycle.astrbot_config["dashboard"]["oauth"] = {
        "enable": True,
        "allow_any_account": False,
        "providers": providers,
        **overrides,
    }


@pytest.mark.asyncio
async def test_oauth_providers_are_hidden_until_enabled(
    app: FastAPIAppAdapter, core_lifecycle_td: AstrBotCoreLifecycle
):
    test_client = app.test_client()
    core_lifecycle_td.astrbot_config["dashboard"]["oauth"]["enable"] = False

    response = await test_client.get("/api/v1/auth/oauth/providers")
    data = await response.get_json()

    assert response.status_code == 200
    assert data["status"] == "ok"
    assert data["data"]["providers"] == []


@pytest.mark.asyncio
async def test_oauth_providers_are_listed_when_enabled(
    app: FastAPIAppAdapter, core_lifecycle_td: AstrBotCoreLifecycle
):
    test_client = app.test_client()
    _enable_oauth(core_lifecycle_td)

    response = await test_client.get("/api/v1/auth/oauth/providers")
    data = await response.get_json()

    assert response.status_code == 200
    assert data["status"] == "ok"
    providers = data["data"]["providers"]
    assert [provider["id"] for provider in providers] == ["github"]
    assert providers[0]["label"] == "GitHub"
    assert providers[0]["authorize_url"] == "/api/v1/auth/oauth/github/authorize"


@pytest.mark.asyncio
async def test_oauth_authorize_redirects_with_pkce_and_state(
    app: FastAPIAppAdapter, core_lifecycle_td: AstrBotCoreLifecycle
):
    test_client = app.test_client()
    _enable_oauth(core_lifecycle_td)

    response = await test_client.get(
        "/api/v1/auth/oauth/github/authorize?redirect=/dashboard/default"
    )

    assert response.status_code == 302
    location = response.headers.get("location")
    assert location.startswith("https://github.com/login/oauth/authorize")

    params = parse_qs(urlparse(location).query)
    assert params["client_id"] == ["test-client-id"]
    assert params["redirect_uri"] == [
        "http://testserver/api/v1/auth/oauth/github/callback"
    ]
    assert params["code_challenge_method"] == ["S256"]
    assert params["code_challenge"]
    assert params["state"]


@pytest.mark.asyncio
async def test_oauth_authorize_rejects_disabled_provider(
    app: FastAPIAppAdapter, core_lifecycle_td: AstrBotCoreLifecycle
):
    test_client = app.test_client()
    _enable_oauth(core_lifecycle_td)
    core_lifecycle_td.astrbot_config["dashboard"]["oauth"]["providers"]["github"][
        "enable"
    ] = False

    response = await test_client.get("/api/v1/auth/oauth/github/authorize")
    data = await response.get_json()

    assert response.status_code == 400
    assert data["status"] == "error"


@pytest.mark.asyncio
async def test_oauth_login_round_trip(
    app: FastAPIAppAdapter,
    core_lifecycle_td: AstrBotCoreLifecycle,
    monkeypatch: pytest.MonkeyPatch,
):
    """A completed OAuth flow hands a dashboard session to the WebUI."""
    test_client = app.test_client()
    _enable_oauth(core_lifecycle_td)
    monkeypatch.setattr(oauth_service_module, "httpx", _FakeHttpx)

    authorize_res = await test_client.get("/api/v1/auth/oauth/github/authorize")
    state = parse_qs(urlparse(authorize_res.headers.get("location")).query)["state"][0]

    callback_res = await test_client.get(
        "/api/v1/auth/oauth/github/callback?code=auth-code&state=" + state
    )
    assert callback_res.status_code == 200
    assert "astrbot_dashboard_jwt" in callback_res.headers.get("set-cookie", "")

    match = HANDOFF_PATTERN.search(callback_res.text)
    assert match is not None
    handoff = match.group(1)

    exchange_res = await test_client.post(
        "/api/v1/auth/oauth/exchange",
        json={"handoff": handoff},
    )
    exchange_data = await exchange_res.get_json()
    assert exchange_res.status_code == 200
    assert exchange_data["status"] == "ok"
    assert exchange_data["data"]["token"]
    assert exchange_data["data"]["provider"] == "github"
    assert (
        exchange_data["data"]["username"]
        == core_lifecycle_td.astrbot_config["dashboard"]["username"]
    )

    replay_res = await test_client.post(
        "/api/v1/auth/oauth/exchange",
        json={"handoff": handoff},
    )
    replay_data = await replay_res.get_json()
    assert replay_res.status_code == 400
    assert replay_data["status"] == "error"


@pytest.mark.asyncio
async def test_oauth_login_rejects_unknown_account(
    app: FastAPIAppAdapter,
    core_lifecycle_td: AstrBotCoreLifecycle,
    monkeypatch: pytest.MonkeyPatch,
):
    test_client = app.test_client()
    _enable_oauth(core_lifecycle_td, github={"allowed_users": ["someone-else"]})
    monkeypatch.setattr(oauth_service_module, "httpx", _FakeHttpx)

    authorize_res = await test_client.get("/api/v1/auth/oauth/github/authorize")
    state = parse_qs(urlparse(authorize_res.headers.get("location")).query)["state"][0]

    callback_res = await test_client.get(
        "/api/v1/auth/oauth/github/callback?code=auth-code&state=" + state
    )
    data = await callback_res.get_json()

    assert callback_res.status_code == 400
    assert data["status"] == "error"
    assert data["message"] == "This account is not allowed to sign in."


@pytest.mark.asyncio
async def test_oauth_login_rejects_tampered_state(
    app: FastAPIAppAdapter,
    core_lifecycle_td: AstrBotCoreLifecycle,
    monkeypatch: pytest.MonkeyPatch,
):
    test_client = app.test_client()
    _enable_oauth(core_lifecycle_td)
    monkeypatch.setattr(oauth_service_module, "httpx", _FakeHttpx)

    callback_res = await test_client.get(
        "/api/v1/auth/oauth/github/callback?code=auth-code&state=tampered"
    )
    data = await callback_res.get_json()

    assert callback_res.status_code == 400
    assert data["status"] == "error"
    assert data["message"] == "Invalid or expired OAuth state"


@pytest.mark.asyncio
async def test_oauth_login_allows_any_account_when_configured(
    app: FastAPIAppAdapter,
    core_lifecycle_td: AstrBotCoreLifecycle,
    monkeypatch: pytest.MonkeyPatch,
):
    test_client = app.test_client()
    _enable_oauth(
        core_lifecycle_td,
        allow_any_account=True,
        github={"allowed_users": [], "allowed_emails": []},
    )
    monkeypatch.setattr(oauth_service_module, "httpx", _FakeHttpx)

    authorize_res = await test_client.get("/api/v1/auth/oauth/github/authorize")
    state = parse_qs(urlparse(authorize_res.headers.get("location")).query)["state"][0]

    callback_res = await test_client.get(
        "/api/v1/auth/oauth/github/callback?code=auth-code&state=" + state
    )
    assert callback_res.status_code == 200
    assert HANDOFF_PATTERN.search(callback_res.text) is not None
