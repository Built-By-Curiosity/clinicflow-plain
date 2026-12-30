from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from clinicflow_api.api.deps import AdminOnly, DbSession
from clinicflow_api.core.security import hash_password
from clinicflow_api.models import User
from clinicflow_api.schemas import UserCreate, UserOut

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(_: AdminOnly, db: DbSession) -> list[User]:
    return list(db.scalars(select(User).order_by(User.role, User.full_name)))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, _: AdminOnly, db: DbSession) -> User:
    if db.scalars(select(User).where(User.email == body.email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with that email already exists")
    user = User(
        email=body.email,
        full_name=body.full_name,
        role=body.role,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    return user
