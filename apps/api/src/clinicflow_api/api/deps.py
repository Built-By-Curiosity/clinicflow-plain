"""Shared route dependencies: DB session, clock, current user and role checks.

Every feature route declares `Depends(require_roles(...))` - there are no anonymous
routes apart from /health and /auth/login.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from clinicflow_api.core.security import InvalidTokenError, decode_access_token
from clinicflow_api.db import get_db
from clinicflow_api.models import Role, User

DbSession = Annotated[Session, Depends(get_db)]

_bearer = HTTPBearer(auto_error=False)


def get_now() -> datetime:
    """The current time (UTC). A dependency so tests can pin the clock."""
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(get_now)]


def get_current_user(
    db: DbSession,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None or creds.scheme.lower() != "bearer":
        raise unauthorized
    try:
        user_id = decode_access_token(creds.credentials)
    except InvalidTokenError:
        raise unauthorized from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    allowed = frozenset(roles)

    def check(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return user

    return check


ALL_STAFF = (Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST)
FRONT_DESK = (Role.ADMIN, Role.RECEPTIONIST)

AnyStaff = Annotated[User, Depends(require_roles(*ALL_STAFF))]
FrontDesk = Annotated[User, Depends(require_roles(*FRONT_DESK))]
AdminOnly = Annotated[User, Depends(require_roles(Role.ADMIN))]
AdminOrDoctor = Annotated[User, Depends(require_roles(Role.ADMIN, Role.DOCTOR))]
