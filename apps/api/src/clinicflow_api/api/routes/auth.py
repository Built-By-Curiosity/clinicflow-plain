import secrets

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from clinicflow_api.api.deps import AnyStaff, DbSession
from clinicflow_api.core.config import get_settings
from clinicflow_api.core.security import create_access_token, hash_password, verify_password
from clinicflow_api.models import User
from clinicflow_api.schemas import LoginRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

# Checked when the email is unknown, so response time does not reveal which staff emails
# exist. A hash of a random throwaway value made at startup.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: DbSession) -> TokenResponse:
    user = db.scalars(select(User).where(User.email == body.email)).first()
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not ok or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return TokenResponse(
        access_token=create_access_token(user.id, user.role.value),
        expires_in=get_settings().jwt_expire_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def me(user: AnyStaff) -> User:
    return user
