from datetime import UTC, datetime, timedelta

import jwt
import pytest
from conftest import PASSWORD, MakeStaff, Staff
from fastapi.testclient import TestClient

from clinicflow_api.core.config import get_settings
from clinicflow_api.core.security import create_access_token, hash_password, verify_password
from clinicflow_api.models import Role

pytestmark = pytest.mark.db


def test_password_hash_is_bcrypt_and_verifies() -> None:
    h = hash_password("s3cret-pass")
    assert h.startswith("$2") and "s3cret-pass" not in h
    assert verify_password("s3cret-pass", h)
    assert not verify_password("wrong", h)
    assert not verify_password("x", "not-a-hash")


def test_login_returns_expiring_jwt(api: TestClient, receptionist: Staff) -> None:
    res = api.post("/auth/login", json={"email": receptionist.user.email, "password": PASSWORD})
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"  # noqa: S105
    assert body["user"]["role"] == "RECEPTIONIST"
    assert "password_hash" not in body["user"]
    claims = jwt.decode(body["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
    assert claims["sub"] == str(receptionist.id)
    assert claims["exp"] - claims["iat"] == body["expires_in"]


def test_login_email_is_case_insensitive(api: TestClient, receptionist: Staff) -> None:
    res = api.post(
        "/auth/login", json={"email": receptionist.user.email.upper(), "password": PASSWORD}
    )
    assert res.status_code == 200


@pytest.mark.parametrize("which", ["wrong_password", "unknown_email"])
def test_login_rejects_bad_credentials_with_same_message(
    api: TestClient, receptionist: Staff, which: str
) -> None:
    email = receptionist.user.email if which == "wrong_password" else "nobody@clinic.test"
    password = "wrong-password" if which == "wrong_password" else PASSWORD
    res = api.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 401
    assert res.json() == {"detail": "Incorrect email or password"}


def test_inactive_user_cannot_log_in_or_use_token(api: TestClient, make_staff: MakeStaff) -> None:
    gone = make_staff(Role.RECEPTIONIST, active=False)
    res = api.post("/auth/login", json={"email": gone.user.email, "password": PASSWORD})
    assert res.status_code == 401
    assert api.get("/auth/me", headers=gone.headers).status_code == 401


def test_me(api: TestClient, doctor: Staff) -> None:
    res = api.get("/auth/me", headers=doctor.headers)
    assert res.status_code == 200
    assert res.json()["id"] == doctor.id


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer not-a-jwt"}, {"Authorization": "Basic abc"}],
)
def test_protected_routes_need_a_valid_token(api: TestClient, headers: dict[str, str]) -> None:
    assert api.get("/auth/me", headers=headers).status_code == 401
    assert api.get("/patients", headers=headers).status_code == 401


def test_expired_token_is_rejected(api: TestClient, receptionist: Staff) -> None:
    old = datetime.now(UTC) - timedelta(days=2)
    token = create_access_token(receptionist.id, "RECEPTIONIST", now=old)
    res = api.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_token_signed_with_other_key_is_rejected(api: TestClient, receptionist: Staff) -> None:
    forged = jwt.encode(
        {"sub": str(receptionist.id), "exp": datetime.now(UTC) + timedelta(hours=1)},
        "some-other-secret-key-0123456789abcdef",
        algorithm="HS256",
    )
    res = api.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert res.status_code == 401


def test_every_feature_route_requires_auth(api: TestClient) -> None:
    """No anonymous feature routes: all but /health and /auth/login answer 401 without a token."""
    public = {("GET", "/health"), ("POST", "/auth/login")}
    spec = api.get("/openapi.json").json()
    checked = 0
    for path, ops in spec["paths"].items():
        concrete = path.replace("{doctor_id}", "1").replace("{patient_id}", "1")
        concrete = concrete.replace("{appointment_id}", "1")
        for method in ops:
            if (method.upper(), path) in public:
                continue
            res = api.request(method.upper(), concrete, params={"date": "2030-01-08"}, json={})
            assert res.status_code == 401, f"{method.upper()} {path} -> {res.status_code}"
            checked += 1
    assert checked >= 15


def test_only_admin_manages_users(api: TestClient, admin: Staff, receptionist: Staff) -> None:
    new = {
        "email": "New.Doc@Clinic.test",
        "full_name": "Dr. New",
        "role": "DOCTOR",
        "password": "long-enough-pw",
    }
    assert api.post("/users", json=new, headers=receptionist.headers).status_code == 403
    assert api.get("/users", headers=receptionist.headers).status_code == 403

    res = api.post("/users", json=new, headers=admin.headers)
    assert res.status_code == 201
    assert res.json()["email"] == "new.doc@clinic.test"
    assert api.post("/users", json=new, headers=admin.headers).status_code == 409
    login = api.post("/auth/login", json={"email": new["email"], "password": new["password"]})
    assert login.status_code == 200


def test_user_password_must_be_8_chars(api: TestClient, admin: Staff) -> None:
    body = {"email": "a@clinic.test", "full_name": "A", "role": "ADMIN", "password": "short"}
    assert api.post("/users", json=body, headers=admin.headers).status_code == 422
