from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from astrbot.dashboard.responses import ApiError, ok
from astrbot.dashboard.schemas import (
    AccountCreateRequest,
    AccountManageUpdateRequest,
)
from astrbot.dashboard.services.account_service import (
    AccountService,
    AccountServiceError,
)

from .auth import AuthContext, require_scope

router = APIRouter(tags=["Accounts"])

# The account endpoints are only reachable from a dashboard session. An API key
# owns every scope, so it must not be able to manage the login accounts.
ACCOUNT_SCOPE = "account"


async def require_account_scope(request: Request) -> AuthContext:
    """Require a dashboard session that may manage the accounts.

    Args:
        request: Current FastAPI request.

    Returns:
        Authentication context for the authorized caller.

    Raises:
        ApiError: When the caller is not allowed to manage the accounts.
    """
    auth = await require_scope(request, ACCOUNT_SCOPE)
    if auth.via == "api_key":
        raise ApiError("API Key 无法管理登录账户", status_code=403)
    return auth


def get_service(request: Request) -> AccountService:
    return request.app.state.services.accounts


def get_default_username(request: Request) -> str:
    return request.app.state.services.accounts.default_username()


def _raise_account_error(exc: AccountServiceError) -> None:
    status_code = exc.args[1] if len(exc.args) > 1 else 400
    raise ApiError(str(exc), status_code=status_code) from exc


@router.get("/accounts")
async def list_accounts(
    _auth: AuthContext = Depends(require_account_scope),
    service: AccountService = Depends(get_service),
    default_username: str = Depends(get_default_username),
):
    return ok(
        {
            "accounts": await service.list_accounts(default_username),
            "roles": service.role_catalog(),
            "scopes": service.scope_catalog(),
        }
    )


@router.post("/accounts")
async def create_account(
    payload: AccountCreateRequest,
    _auth: AuthContext = Depends(require_account_scope),
    service: AccountService = Depends(get_service),
    default_username: str = Depends(get_default_username),
):
    try:
        return ok(
            await service.create_account(
                username=payload.username,
                password=payload.password,
                role=payload.role,
                scopes=payload.scopes,
                enabled=payload.enabled,
                default_username=default_username,
            )
        )
    except AccountServiceError as exc:
        _raise_account_error(exc)


@router.put("/accounts/{username}")
async def update_account(
    username: str,
    payload: AccountManageUpdateRequest,
    _auth: AuthContext = Depends(require_account_scope),
    service: AccountService = Depends(get_service),
    default_username: str = Depends(get_default_username),
):
    try:
        return ok(
            await service.update_account(
                username,
                password=payload.password,
                role=payload.role,
                scopes=payload.scopes,
                scopes_provided=payload.scopes is not None,
                enabled=payload.enabled,
                default_username=default_username,
            )
        )
    except AccountServiceError as exc:
        _raise_account_error(exc)


@router.delete("/accounts/{username}")
async def delete_account(
    username: str,
    _auth: AuthContext = Depends(require_account_scope),
    service: AccountService = Depends(get_service),
    default_username: str = Depends(get_default_username),
):
    try:
        await service.delete_account(username, default_username=default_username)
        return ok()
    except AccountServiceError as exc:
        _raise_account_error(exc)
