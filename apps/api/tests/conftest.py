import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Protocol

import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import Connection
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

API_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = API_DIR.parents[1]

# Tests use TEST_DATABASE_URL (from the environment or a .env file) and never DATABASE_URL,
# so a test run can never touch the development database. CI sets DATABASE_URL directly to
# its throwaway test database, so the CI fallback below still works.
_dotenv = {**dotenv_values(REPO_ROOT / ".env"), **dotenv_values(API_DIR / ".env")}
_test_url = os.environ.get("TEST_DATABASE_URL") or _dotenv.get("TEST_DATABASE_URL")
if _test_url:
    os.environ["DATABASE_URL"] = _test_url
os.environ.setdefault("DATABASE_URL", "postgresql://clinic:clinic@localhost:5432/clinicflow_test")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-real-0123456789")

from clinicflow_api.api.deps import get_now  # noqa: E402  (env must be set first)
from clinicflow_api.core.clinic import CLINIC_TZ, OPENING_HOURS  # noqa: E402
from clinicflow_api.core.security import create_access_token, hash_password  # noqa: E402
from clinicflow_api.db import get_db, get_engine  # noqa: E402
from clinicflow_api.main import create_app  # noqa: E402
from clinicflow_api.models import Availability, Patient, Role, User  # noqa: E402
from clinicflow_api.services.reminders import MockSender, get_sender  # noqa: E402

_migrated = False


def _ensure_migrated() -> None:
    """Bring the test database to the latest Alembic revision, once per test run."""
    global _migrated
    if not _migrated:
        command.upgrade(Config(str(API_DIR / "alembic.ini")), "head")
        _migrated = True


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def db_connection() -> Iterator[Connection]:
    """A real Postgres connection inside a transaction that is always rolled back.

    Locally, tests marked `db` are skipped when Postgres is unreachable.
    In CI (CI=true) an unreachable database is a failure, never a skip.
    """
    try:
        conn = get_engine().connect()
    except OperationalError:
        if os.environ.get("CI"):
            raise
        pytest.skip("PostgreSQL not reachable - set TEST_DATABASE_URL in .env to run db tests")
    _ensure_migrated()
    trans = conn.begin()
    try:
        yield conn
    finally:
        trans.rollback()
        conn.close()


@pytest.fixture
def db_session(db_connection: Connection) -> Iterator[Session]:
    """ORM session bound to the rolled-back transaction; commits stay inside it."""
    session = Session(
        bind=db_connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()


# --- API fixtures for feature tests (CLIN-101) ----------------------------------------------

# Pinned clock: Monday 2030-01-07 06:00 in the clinic (America/Chicago, UTC-6).
NOW = datetime(2030, 1, 7, 12, 0, tzinfo=UTC)
PASSWORD = "correct-horse-battery"  # noqa: S105 - synthetic test accounts only
_PASSWORD_HASH = hash_password(PASSWORD)  # hashed once: bcrypt is deliberately slow


@pytest.fixture
def sender() -> MockSender:
    return MockSender()


@pytest.fixture
def api(db_session: Session, sender: MockSender) -> Iterator[TestClient]:
    """TestClient whose requests use the rolled-back test session and the pinned clock."""
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_now] = lambda: NOW
    app.dependency_overrides[get_sender] = lambda: sender
    with TestClient(app) as c:
        yield c


@dataclass
class Staff:
    user: User
    headers: dict[str, str]

    @property
    def id(self) -> int:
        return self.user.id


class MakeStaff(Protocol):
    def __call__(self, role: Role, name: str | None = None, active: bool = True) -> Staff: ...


@pytest.fixture
def make_staff(db_session: Session) -> MakeStaff:
    counter = iter(range(1, 10_000))

    def make(role: Role, name: str | None = None, active: bool = True) -> Staff:
        n = next(counter)
        user = User(
            email=f"{role.value.lower()}{n}@clinic.test",
            full_name=name or f"Test {role.value.title()} {n}",
            role=role,
            password_hash=_PASSWORD_HASH,
            is_active=active,
        )
        db_session.add(user)
        db_session.flush()
        token = create_access_token(user.id, role.value)
        return Staff(user, {"Authorization": f"Bearer {token}"})

    return make


@pytest.fixture
def admin(make_staff: MakeStaff) -> Staff:
    return make_staff(Role.ADMIN)


@pytest.fixture
def receptionist(make_staff: MakeStaff) -> Staff:
    return make_staff(Role.RECEPTIONIST)


@pytest.fixture
def doctor(make_staff: MakeStaff, db_session: Session) -> Staff:
    """A doctor working clinic opening hours (Mon-Fri 08-17, Sat 09-13)."""
    d = make_staff(Role.DOCTOR, "Dr. Test One")
    add_opening_hours(db_session, d.id)
    return d


@pytest.fixture
def doctor2(make_staff: MakeStaff, db_session: Session) -> Staff:
    d = make_staff(Role.DOCTOR, "Dr. Test Two")
    add_opening_hours(db_session, d.id)
    return d


def add_opening_hours(db: Session, doctor_id: int) -> None:
    db.add_all(
        Availability(doctor_id=doctor_id, weekday=wd, start_time=s, end_time=e)
        for wd, (s, e) in OPENING_HOURS.items()
    )
    db.flush()


@pytest.fixture
def patient(db_session: Session, receptionist: Staff) -> Patient:
    p = Patient(
        first_name="Synthia",
        last_name="Fakerson",
        date_of_birth=date(1990, 5, 17),
        phone="+1 312 555 0199",
        email="synthia@example.test",
        created_by_id=receptionist.id,
    )
    db_session.add(p)
    db_session.flush()
    return p


def clinic_time(day: date, hh: int, mm: int = 0) -> str:
    """ISO string for a clinic-local wall-clock time."""
    return datetime.combine(day, time(hh, mm), tzinfo=CLINIC_TZ).isoformat()
