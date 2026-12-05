from __future__ import annotations

import html

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from astrbot.dashboard.responses import ApiError, ok
from astrbot.dashboard.services.auth_service import AuthService
from astrbot.dashboard.services.oauth_service import OAuthService, OAuthServiceError

router = APIRouter(tags=["Auth"])


class OAuthHandoffRequest(BaseModel):
    """Request body used to redeem a one-time OAuth handoff identifier."""

    handoff: str = Field(..., min_length=8, max_length=256)


def get_oauth_service(request: Request) -> OAuthService:
    """Return the OAuth service bound to the running application.

    Args:
        request: Current FastAPI request.

    Returns:
        The OAuth service instance.
    """
    return request.app.state.services.oauth


def get_auth_service(request: Request) -> AuthService:
    """Return the authentication service bound to the running application.

    Args:
        request: Current FastAPI request.

    Returns:
        The auth service instance.
    """
    return request.app.state.services.auth


def _callback_url(request: Request, provider_id: str) -> str:
    """Build the absolute callback URL of a provider.

    Args:
        request: Current FastAPI request.
        provider_id: Identifier of the provider.

    Returns:
        The absolute callback URL.
    """
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/v1/auth/oauth/{provider_id}/callback"


def _safe_redirect_path(raw: str | None) -> str:
    """Normalize a client supplied redirect path.

    Args:
        raw: The requested redirect path.

    Returns:
        A relative path that stays inside the dashboard, or an empty string.
    """
    if not raw:
        return ""
    path = str(raw).strip()
    if not path.startswith("/") or path.startswith("//"):
        return ""
    return path


def _handoff_page(base_url: str, handoff: str) -> str:
    """Build the HTML page that hands the session back to the dashboard.

    Args:
        base_url: Absolute base URL of the dashboard.
        handoff: One-time identifier of the pending session.

    Returns:
        The HTML document that redirects the browser to the dashboard.
    """
    target = html.escape(f"{base_url}/#/auth/oauth/callback?handoff={handoff}")
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        "<title>Signing in…</title></head><body>"
        "<p>Signing in…</p>"
        f"<script>window.location.replace({target});</script>"
        "</body></html>"
    )


@router.get("/auth/oauth/providers")
async def oauth_providers(
    service: OAuthService = Depends(get_oauth_service),
):
    """List the OAuth providers available for dashboard login."""
    return ok({"providers": service.list_providers()})


@router.get("/auth/oauth/{provider_id}/authorize")
async def oauth_authorize(
    provider_id: str,
    request: Request,
    service: OAuthService = Depends(get_oauth_service),
):
    """Redirect the browser to the provider authorization page.

    Args:
        provider_id: Identifier of the OAuth provider.
        request: Current FastAPI request.
        service: The OAuth service.

    Returns:
        A redirect response pointing at the provider.

    Raises:
        ApiError: When the provider is not enabled or misconfigured.
    """
    redirect_path = _safe_redirect_path(request.query_params.get("redirect"))
    try:
        authorize_url = service.build_authorize_url(
            provider_id,
            service.resolve_redirect_uri(
                provider_id,
                _callback_url(request, provider_id),
            ),
            redirect_path,
        )
    except OAuthServiceError as exc:
        raise ApiError(str(exc), status_code=400) from exc
    return RedirectResponse(authorize_url, status_code=302)


@router.get("/auth/oauth/{provider_id}/callback")
async def oauth_callback(
    provider_id: str,
    request: Request,
    service: OAuthService = Depends(get_oauth_service),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Complete the OAuth login and hand the session to the dashboard.

    Args:
        provider_id: Identifier of the OAuth provider.
        request: Current FastAPI request.
        service: The OAuth service.
        auth_service: The auth service used to issue the dashboard token.

    Returns:
        An HTML page that redirects the browser to the dashboard.

    Raises:
        ApiError: When the provider reported an error or the flow failed.
    """
    provider_error = str(request.query_params.get("error", "") or "")
    if provider_error:
        raise ApiError(f"The {provider_id} provider returned an error", status_code=400)

    code = str(request.query_params.get("code", "") or "")
    state = str(request.query_params.get("state", "") or "")
    if not code or not state:
        raise ApiError(
            "The OAuth callback is missing the code or state", status_code=400
        )

    try:
        identity = await service.complete_login(
            provider_id,
            code,
            state,
            service.resolve_redirect_uri(
                provider_id,
                _callback_url(request, provider_id),
            ),
        )
    except OAuthServiceError as exc:
        raise ApiError(str(exc), status_code=400) from exc

    token = auth_service.generate_jwt(
        await auth_service.resolve_oauth_account(
            identity.get("provider_username", ""),
            identity["username"],
        ),
        auth_source="oauth",
    )
    handoff = service.create_handoff(
        {
            "token": token,
            "username": identity["username"],
            "redirect": identity.get("redirect", ""),
            "provider": provider_id,
        }
    )

    base_url = str(request.base_url).rstrip("/")
    response = HTMLResponse(_handoff_page(base_url, handoff))
    response.set_cookie(
        "astrbot_dashboard_jwt",
        token,
        max_age=7 * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/auth/oauth/exchange")
async def oauth_exchange(
    payload: OAuthHandoffRequest,
    service: OAuthService = Depends(get_oauth_service),
):
    """Redeem a one-time OAuth handoff identifier for a dashboard session.

    Args:
        payload: The handoff identifier returned by the callback redirect.
        service: The OAuth service.

    Returns:
        The dashboard token and the signed-in username.

    Raises:
        ApiError: When the handoff identifier is unknown or expired.
    """
    handoff = service.consume_handoff(payload.handoff)
    if not handoff:
        raise ApiError(
            "The OAuth session expired, please sign in again", status_code=400
        )
    return ok(
        {
            "token": handoff.get("token", ""),
            "username": handoff.get("username", ""),
            "redirect": handoff.get("redirect", ""),
            "provider": handoff.get("provider", ""),
        }
    )
