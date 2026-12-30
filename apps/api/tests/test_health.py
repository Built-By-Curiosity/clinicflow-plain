import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from clinicflow_api.core.config import SettingsError, load_settings
from clinicflow_api.db import to_sqlalchemy_url


def test_health_ok(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "clinicflow-api"}


def test_unknown_route_is_404(client: TestClient) -> None:
    assert client.get("/nope").status_code == 404


def test_bad_settings_name_the_key_but_never_echo_the_value() -> None:
    bad_secret = "tooshort"  # noqa: S105 - deliberately invalid test value
    with pytest.raises(SettingsError) as exc:
        load_settings(DATABASE_URL="postgresql://x", JWT_SECRET=bad_secret)
    assert "JWT_SECRET" in str(exc.value)
    assert bad_secret not in str(exc.value)
    assert exc.value.__cause__ is None  # original error (which holds the value) is dropped


def test_plain_postgres_url_uses_psycopg_driver() -> None:
    assert to_sqlalchemy_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


@pytest.mark.db
def test_database_reachable(db_connection: Connection) -> None:
    assert db_connection.execute(text("SELECT 1")).scalar_one() == 1
