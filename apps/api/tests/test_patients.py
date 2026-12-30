import logging

import pytest
from conftest import Staff
from fastapi.testclient import TestClient

from clinicflow_api.models import Patient

pytestmark = pytest.mark.db

NEW_PATIENT = {
    "first_name": "  Rowan ",
    "last_name": "Placeholder",
    "date_of_birth": "1988-02-29",
    "phone": "+1 312 555 0142",
    "email": "Rowan@Example.test",
}


def test_receptionist_registers_patient(api: TestClient, receptionist: Staff) -> None:
    res = api.post("/patients", json=NEW_PATIENT, headers=receptionist.headers)
    assert res.status_code == 201
    body = res.json()
    assert body["first_name"] == "Rowan"  # trimmed
    assert body["email"] == "rowan@example.test"  # normalised
    assert body["has_intake"] is False
    got = api.get(f"/patients/{body['id']}", headers=receptionist.headers)
    assert got.json() == body


def test_registration_never_logs_personal_fields(
    api: TestClient, receptionist: Staff, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        res = api.post("/patients", json=NEW_PATIENT, headers=receptionist.headers)
        api.put(
            f"/patients/{res.json()['id']}/intake",
            json={"reason_for_visit": "Persistent cough", "allergies": "Penicillin"},
            headers=receptionist.headers,
        )
    text = caplog.text + " ".join(str(getattr(r, "meta", "")) for r in caplog.records)
    for value in (
        "Rowan",
        "Placeholder",
        "1988-02-29",
        "555 0142",
        "rowan@",
        "cough",
        "Penicillin",
    ):
        assert value not in text
    assert "patient registered" in caplog.text


def test_doctor_cannot_register_patients(api: TestClient, doctor: Staff) -> None:
    assert api.post("/patients", json=NEW_PATIENT, headers=doctor.headers).status_code == 403


@pytest.mark.parametrize(
    "change",
    [
        {"first_name": ""},
        {"first_name": "   "},
        {"date_of_birth": "not-a-date"},
        {"date_of_birth": "2031-01-01"},  # in the future (clock is 2030-01-07)
        {"phone": "call me"},
        {"email": "not-an-email"},
        {"ssn": "123-45-6789"},  # unknown fields are rejected
    ],
)
def test_registration_validates_input(
    api: TestClient, receptionist: Staff, change: dict[str, str]
) -> None:
    res = api.post("/patients", json={**NEW_PATIENT, **change}, headers=receptionist.headers)
    assert res.status_code == 422


def test_last_name_and_dob_are_required(api: TestClient, receptionist: Staff) -> None:
    res = api.post("/patients", json={"first_name": "Only"}, headers=receptionist.headers)
    assert res.status_code == 422


def test_search_by_name_or_phone(api: TestClient, doctor: Staff, patient: Patient) -> None:
    for q in ("synth", "FAKERSON", "Synthia Fak", "555 0199"):
        res = api.get("/patients", params={"q": q}, headers=doctor.headers)
        assert [p["id"] for p in res.json()] == [patient.id], q
    none = api.get("/patients", params={"q": "zzz-nobody"}, headers=doctor.headers)
    assert none.json() == []


def test_update_patient(api: TestClient, receptionist: Staff, patient: Patient) -> None:
    res = api.patch(
        f"/patients/{patient.id}", json={"phone": "+1 312 555 0177"}, headers=receptionist.headers
    )
    assert res.status_code == 200
    assert res.json()["phone"] == "+1 312 555 0177"
    assert res.json()["last_name"] == "Fakerson"
    bad = api.patch(
        f"/patients/{patient.id}", json={"last_name": None}, headers=receptionist.headers
    )
    assert bad.status_code == 422


def test_unknown_patient_is_404(api: TestClient, receptionist: Staff) -> None:
    assert api.get("/patients/999999", headers=receptionist.headers).status_code == 404
    assert api.get("/patients/999999/intake", headers=receptionist.headers).status_code == 404


def test_intake_create_read_update(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    url = f"/patients/{patient.id}/intake"
    assert api.get(url, headers=doctor.headers).status_code == 404

    first = {
        "reason_for_visit": "Sore throat for 3 days",
        "allergies": "None known",
        "medications": None,
        "emergency_contact_name": "Morgan Fakerson",
        "emergency_contact_phone": "+1 312 555 0198",
    }
    res = api.put(url, json=first, headers=receptionist.headers)
    assert res.status_code == 200
    assert res.json()["reason_for_visit"] == "Sore throat for 3 days"

    # Doctors can read the intake (but not write it).
    assert api.get(url, headers=doctor.headers).json()["allergies"] == "None known"
    assert api.put(url, json=first, headers=doctor.headers).status_code == 403

    second = api.put(url, json={"reason_for_visit": "Follow-up"}, headers=receptionist.headers)
    assert second.status_code == 200
    assert second.json()["reason_for_visit"] == "Follow-up"
    assert second.json()["allergies"] is None  # PUT replaces the form
    assert api.get(f"/patients/{patient.id}", headers=doctor.headers).json()["has_intake"]


@pytest.mark.parametrize("reason", [None, "", "    "])
def test_intake_requires_reason_for_visit(
    api: TestClient, receptionist: Staff, patient: Patient, reason: str | None
) -> None:
    body = {} if reason is None else {"reason_for_visit": reason}
    res = api.put(f"/patients/{patient.id}/intake", json=body, headers=receptionist.headers)
    assert res.status_code == 422
