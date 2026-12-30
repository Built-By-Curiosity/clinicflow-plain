import logging
from datetime import date

import pytest
from conftest import Staff, clinic_time
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from clinicflow_api.models import NotificationChannel, Patient
from clinicflow_api.services.reminders import MockSender

pytestmark = pytest.mark.db

MONDAY = date(2030, 1, 7)  # today on the pinned clock (06:00 clinic time)
TUESDAY = date(2030, 1, 8)


def book(api: TestClient, staff: Staff, patient: Patient, doctor: Staff, start: str) -> int:
    res = api.post(
        "/appointments",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "visit_type": "STANDARD",
            "start_at": start,
        },
        headers=staff.headers,
    )
    assert res.status_code == 201, res.text
    return int(res.json()["id"])


def test_due_appointments_get_email_and_sms_once(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient, sender: MockSender
) -> None:
    due = book(api, receptionist, patient, doctor, clinic_time(MONDAY, 10))  # 4 h ahead
    later = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 8))  # 26 h ahead

    res = api.post("/reminders/run", headers=receptionist.headers)
    assert res.status_code == 200
    assert res.json() == {"appointments": 1, "sent": 2}
    assert {(m.appointment_id, m.channel) for m in sender.outbox} == {
        (due, NotificationChannel.EMAIL),
        (due, NotificationChannel.SMS),
    }
    [email] = [m for m in sender.outbox if m.channel == NotificationChannel.EMAIL]
    assert email.to == "synthia@example.test"
    assert "Dr. Test One" in email.body and "10:00 AM" in email.body

    again = api.post("/reminders/run", headers=receptionist.headers)
    assert again.json() == {"appointments": 0, "sent": 0}  # idempotent
    assert len(sender.outbox) == 2

    dash = api.get("/appointments", params={"date": "2030-01-07"}, headers=receptionist.headers)
    assert [r["reminder_sent"] for r in dash.json()] == [True]
    assert later not in {m.appointment_id for m in sender.outbox}


def test_cancelled_appointments_get_no_reminder(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient, sender: MockSender
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(MONDAY, 10))
    api.post(f"/appointments/{appt}/cancel", json={"reason": "x"}, headers=receptionist.headers)
    assert api.post("/reminders/run", headers=receptionist.headers).json()["sent"] == 0
    assert sender.outbox == []


def test_only_channels_with_contact_details_are_used(
    api: TestClient,
    receptionist: Staff,
    doctor: Staff,
    patient: Patient,
    sender: MockSender,
    db_session: Session,
) -> None:
    patient.email = None
    db_session.flush()
    book(api, receptionist, patient, doctor, clinic_time(MONDAY, 10))
    assert api.post("/reminders/run", headers=receptionist.headers).json()["sent"] == 1
    assert [m.channel for m in sender.outbox] == [NotificationChannel.SMS]


def test_reminder_run_roles(
    api: TestClient, admin: Staff, receptionist: Staff, doctor: Staff
) -> None:
    assert api.post("/reminders/run", headers=doctor.headers).status_code == 403
    assert api.post("/reminders/run", headers=admin.headers).status_code == 200
    assert api.get("/reminders/sent", headers=receptionist.headers).status_code == 403
    assert api.get("/reminders/sent", headers=admin.headers).status_code == 200


def test_reminder_logs_ids_only(
    api: TestClient,
    receptionist: Staff,
    doctor: Staff,
    patient: Patient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    book(api, receptionist, patient, doctor, clinic_time(MONDAY, 10))
    with caplog.at_level(logging.INFO):
        api.post("/reminders/run", headers=receptionist.headers)
    assert "mock reminder sent" in caplog.text
    for r in caplog.records:
        blob = r.getMessage() + str(getattr(r, "meta", ""))
        assert "synthia" not in blob.lower() and "555" not in blob
