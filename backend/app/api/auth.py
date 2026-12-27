from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, ServicesDep, limit_auth_by_ip
from app.api.schemas import RefreshIn, RegisterIn, TokenOut, UserOut
from app.auth.service import TokenPair

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_out(pair: TokenPair) -> TokenOut:
    return TokenOut(
        access_token=pair.access_token, refresh_token=pair.refresh_token, expires_in=pair.expires_in
    )


@router.post("/register", status_code=201, dependencies=[Depends(limit_auth_by_ip)])
async def register(body: RegisterIn, services: ServicesDep) -> UserOut:
    user = await services.auth.register(body.email, body.password.get_secret_value())
    return UserOut(id=user.id, email=user.email, created_at=user.created_at)


@router.post("/login", dependencies=[Depends(limit_auth_by_ip)])
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], services: ServicesDep
) -> TokenOut:
    """Form login, so the Authorize button in /docs works. The username is the email."""
    return _token_out(await services.auth.login(form.username, form.password[:1024]))


@router.post("/refresh")
async def refresh(body: RefreshIn, services: ServicesDep) -> TokenOut:
    return _token_out(await services.auth.refresh(body.refresh_token.get_secret_value()))


@router.post("/logout", status_code=204)
async def logout(body: RefreshIn, user: CurrentUser, services: ServicesDep) -> None:
    await services.auth.logout(user.id, body.refresh_token.get_secret_value())


@router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut(id=user.id, email=user.email, created_at=user.created_at)
