import logging
from datetime import UTC, date, datetime, timedelta
from typing import cast

import pytest
from conftest import NOW, Staff, clinic_time
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from clinicflow_api.api.deps import get_now
from clinicflow_api.models import Appointment, AuditLog, Notification, Patient, VisitType
from clinicflow_api.services import scheduling

pytestmark = pytest.mark.db

MONDAY = date(2030, 1, 7)  # today on the pinned clock (06:00 clinic time)
TUESDAY = date(2030, 1, 8)


def book(
    api: TestClient,
    staff: Staff,
    patient: Patient,
    doctor: Staff,
    start: str,
    visit_type: str = "STANDARD",
) -> dict[str, object]:
    res = api.post(
        "/appointments",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "visit_type": visit_type,
            "start_at": start,
        },
        headers=staff.headers,
    )
    return {**res.json(), "http": res.status_code}


def audit(db: Session, appointment_id: int) -> list[AuditLog]:
    return list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.entity_type == "appointment", AuditLog.entity_id == appointment_id)
            .order_by(AuditLog.id)
        )
    )


# --- booking --------------------------------------------------------------------------------


def test_book_appointment(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient, db_session: Session
) -> None:
    res = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9, 0), "NEW_PATIENT")
    assert res["http"] == 201
    assert res["start_at"] == "2030-01-08T15:00:00Z"
    assert res["end_at"] == "2030-01-08T15:30:00Z"  # new-patient visit = 30 min
    assert res["http"] == 201 and res["patient_name"] == "Synthia Fakerson"
    assert res["doctor_name"] == "Dr. Test One"
    assert res["late_cancellation"] is False and res["reminder_sent"] is False

    [entry] = audit(db_session, int(str(res["id"])))
    assert entry.action == "APPOINTMENT_CREATED" and entry.actor_id == receptionist.id
    assert entry.details["start_at"] == "2030-01-08T15:00:00+00:00"
    assert "Synthia" not in str(entry.details)  # no patient personal fields in the audit log


def test_standard_visit_is_15_minutes(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    res = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9, 0))
    assert res["end_at"] == "2030-01-08T15:15:00Z"


def test_admin_can_book_doctor_cannot(
    api: TestClient, admin: Staff, doctor: Staff, patient: Patient
) -> None:
    assert book(api, admin, patient, doctor, clinic_time(TUESDAY, 9))["http"] == 201
    assert book(api, doctor, patient, doctor, clinic_time(TUESDAY, 10))["http"] == 403


@pytest.mark.parametrize(
    ("first", "second", "second_type"),
    [
        ((9, 0), (9, 0), "STANDARD"),  # same slot
        ((9, 0), (8, 45), "NEW_PATIENT"),  # 08:45-09:15 overlaps 09:00-09:15
        ((9, 15), (9, 0), "NEW_PATIENT"),  # 09:00-09:30 overlaps 09:15-09:30
    ],
)
def test_double_booking_is_rejected(
    api: TestClient,
    receptionist: Staff,
    doctor: Staff,
    patient: Patient,
    first: tuple[int, int],
    second: tuple[int, int],
    second_type: str,
) -> None:
    assert book(api, receptionist, patient, doctor, clinic_time(TUESDAY, *first))["http"] == 201
    res = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, *second), second_type)
    assert res["http"] == 409
    assert "overlaps" in str(res["detail"])


def test_back_to_back_and_other_doctor_are_fine(
    api: TestClient, receptionist: Staff, doctor: Staff, doctor2: Staff, patient: Patient
) -> None:
    assert book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9, 0))["http"] == 201
    assert book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9, 15))["http"] == 201
    assert book(api, receptionist, patient, doctor2, clinic_time(TUESDAY, 9, 0))["http"] == 201


def test_database_blocks_overlap_even_without_the_api(
    db_session: Session, doctor: Staff, patient: Patient, receptionist: Staff
) -> None:
    """The exclusion constraint holds even if two requests race past the pre-check."""
    start = datetime(2030, 1, 8, 15, 0, tzinfo=UTC)

    def row(s: datetime, minutes: int) -> Appointment:
        return Appointment(
            patient_id=patient.id,
            doctor_id=doctor.id,
            visit_type=VisitType.STANDARD,
            start_at=s,
            end_at=s + timedelta(minutes=minutes),
            created_by_id=receptionist.id,
        )

    db_session.add(row(start, 30))
    db_session.flush()
    nested = db_session.begin_nested()
    db_session.add(row(start + timedelta(minutes=15), 15))
    with pytest.raises(IntegrityError) as exc:
        db_session.flush()
    assert "ex_appointments_no_overlap" in str(exc.value)
    nested.rollback()


@pytest.mark.parametrize(
    ("start", "why"),
    [
        (clinic_time(TUESDAY, 7, 45), "before the doctor's hours"),
        (clinic_time(TUESDAY, 16, 45), "ok"),  # last standard slot (control)
        (clinic_time(date(2030, 1, 12), 12, 45), "ok"),  # Saturday last slot (control)
        (clinic_time(date(2030, 1, 13), 10, 0), "Sunday - closed"),
        (clinic_time(TUESDAY, 9, 10), "off the 15-minute grid"),
        ("2030-01-06T15:00:00Z", "in the past"),
        (clinic_time(MONDAY, 5, 45), "earlier today (before now)"),
    ],
)
def test_booking_outside_availability_is_rejected(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient, start: str, why: str
) -> None:
    res = book(api, receptionist, patient, doctor, start)
    assert res["http"] == (201 if why == "ok" else 422), why


def test_new_patient_visit_must_fit_before_closing(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    res = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 16, 45), "NEW_PATIENT")
    assert res["http"] == 422


def test_booking_requires_timezone_and_known_ids(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient, admin: Staff
) -> None:
    naive = book(api, receptionist, patient, doctor, "2030-01-08T09:00:00")
    assert naive["http"] == 422
    body = {"doctor_id": doctor.id, "visit_type": "STANDARD", "start_at": clinic_time(TUESDAY, 9)}
    no_patient = api.post(
        "/appointments", json={**body, "patient_id": 999999}, headers=receptionist.headers
    )
    assert no_patient.status_code == 404
    not_a_doctor = api.post(
        "/appointments",
        json={**body, "patient_id": patient.id, "doctor_id": admin.id},
        headers=receptionist.headers,
    )
    assert not_a_doctor.status_code == 404
    bad_type = api.post(
        "/appointments",
        json={**body, "patient_id": patient.id, "visit_type": "SURGERY"},
        headers=receptionist.headers,
    )
    assert bad_type.status_code == 422


def test_free_slots_skip_times_already_past_today(db_session: Session, doctor: Staff) -> None:
    ten_am = datetime(2030, 1, 7, 16, 0, tzinfo=UTC)  # Monday 10:00 clinic time
    slots = scheduling.free_slots(db_session, doctor.id, MONDAY, VisitType.STANDARD, ten_am)
    assert slots[0] == datetime(2030, 1, 7, 16, 15, tzinfo=UTC)


# --- reschedule -----------------------------------------------------------------------------


def test_reschedule(
    api: TestClient,
    receptionist: Staff,
    doctor: Staff,
    doctor2: Staff,
    patient: Patient,
    db_session: Session,
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    res = api.post(
        f"/appointments/{appt['id']}/reschedule",
        json={
            "start_at": clinic_time(TUESDAY, 11, 30),
            "doctor_id": doctor2.id,
            "visit_type": "NEW_PATIENT",
        },
        headers=receptionist.headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert (body["start_at"], body["end_at"]) == ("2030-01-08T17:30:00Z", "2030-01-08T18:00:00Z")
    assert body["doctor_id"] == doctor2.id and body["visit_type"] == "NEW_PATIENT"

    _created, moved = audit(db_session, int(str(appt["id"])))
    assert moved.action == "APPOINTMENT_RESCHEDULED"
    assert moved.details["before"]["start_at"] == "2030-01-08T15:00:00+00:00"
    assert moved.details["after"]["doctor_id"] == doctor2.id

    # The old time is free again.
    assert book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))["http"] == 201


def test_reschedule_may_overlap_its_own_old_time(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9), "NEW_PATIENT")
    res = api.post(
        f"/appointments/{appt['id']}/reschedule",
        json={"start_at": clinic_time(TUESDAY, 9, 15)},
        headers=receptionist.headers,
    )
    assert res.status_code == 200
    assert res.json()["visit_type"] == "NEW_PATIENT"


def test_reschedule_into_a_taken_time_is_rejected(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 10))
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    res = api.post(
        f"/appointments/{appt['id']}/reschedule",
        json={"start_at": clinic_time(TUESDAY, 10)},
        headers=receptionist.headers,
    )
    assert res.status_code == 409
    unchanged = api.get(f"/appointments/{appt['id']}", headers=receptionist.headers).json()
    assert unchanged["start_at"] == "2030-01-08T15:00:00Z"


def test_reschedule_clears_sent_reminder(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient, db_session: Session
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(MONDAY, 10))
    assert api.post("/reminders/run", headers=receptionist.headers).json()["sent"] == 2
    res = api.post(
        f"/appointments/{appt['id']}/reschedule",
        json={"start_at": clinic_time(MONDAY, 11)},
        headers=receptionist.headers,
    )
    assert res.json()["reminder_sent"] is False
    assert db_session.scalars(select(Notification)).all() == []


def test_doctor_cannot_reschedule(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    res = api.post(
        f"/appointments/{appt['id']}/reschedule",
        json={"start_at": clinic_time(TUESDAY, 10)},
        headers=doctor.headers,
    )
    assert res.status_code == 403


# --- cancel ---------------------------------------------------------------------------------


def test_cancel_requires_a_reason(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    for body in ({}, {"reason": ""}, {"reason": "   "}):
        res = api.post(
            f"/appointments/{appt['id']}/cancel", json=body, headers=receptionist.headers
        )
        assert res.status_code == 422


@pytest.mark.parametrize(
    ("day", "hh", "late"),
    [
        (TUESDAY, 9, False),  # 27 h ahead
        (MONDAY, 10, True),  # 4 h ahead
    ],
)
def test_cancel_flags_late_cancellations(
    api: TestClient,
    receptionist: Staff,
    doctor: Staff,
    patient: Patient,
    db_session: Session,
    day: date,
    hh: int,
    late: bool,
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(day, hh))
    res = api.post(
        f"/appointments/{appt['id']}/cancel",
        json={"reason": "Patient is unwell"},
        headers=receptionist.headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "CANCELLED" and body["cancel_reason"] == "Patient is unwell"
    assert body["late_cancellation"] is late
    assert body["cancelled_at"] == NOW.isoformat().replace("+00:00", "Z")
    entry = audit(db_session, int(str(appt["id"])))[-1]
    assert entry.action == "APPOINTMENT_CANCELLED"
    assert entry.details == {"late_cancellation": late}


def test_cancel_exactly_24h_ahead_is_not_late(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    # Book Tuesday 08:00 clinic time (26 h ahead), then cancel 2 h later: exactly 24 h before.
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 8))
    app = cast(FastAPI, api.app)
    app.dependency_overrides[get_now] = lambda: NOW + timedelta(hours=2)
    res = api.post(
        f"/appointments/{appt['id']}/cancel", json={"reason": "Clash"}, headers=receptionist.headers
    )
    assert res.json()["late_cancellation"] is False
    app.dependency_overrides[get_now] = lambda: NOW + timedelta(hours=2, minutes=1)
    appt2 = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 8))
    res2 = api.post(
        f"/appointments/{appt2['id']}/cancel",
        json={"reason": "Clash"},
        headers=receptionist.headers,
    )
    assert res2.json()["late_cancellation"] is True


def test_cannot_cancel_twice(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    url = f"/appointments/{appt['id']}/cancel"
    assert api.post(url, json={"reason": "x"}, headers=receptionist.headers).status_code == 200
    assert api.post(url, json={"reason": "x"}, headers=receptionist.headers).status_code == 409
    resched = api.post(
        f"/appointments/{appt['id']}/reschedule",
        json={"start_at": clinic_time(TUESDAY, 10)},
        headers=receptionist.headers,
    )
    assert resched.status_code == 409


def test_cancelled_time_can_be_rebooked(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    api.post(
        f"/appointments/{appt['id']}/cancel", json={"reason": "x"}, headers=receptionist.headers
    )
    assert book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))["http"] == 201


def test_doctor_cannot_cancel(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    res = api.post(
        f"/appointments/{appt['id']}/cancel", json={"reason": "x"}, headers=doctor.headers
    )
    assert res.status_code == 403


def test_unknown_appointment_is_404(api: TestClient, receptionist: Staff) -> None:
    assert api.get("/appointments/999999", headers=receptionist.headers).status_code == 404
    res = api.post(
        "/appointments/999999/cancel", json={"reason": "x"}, headers=receptionist.headers
    )
    assert res.status_code == 404


# --- daily dashboard ------------------------------------------------------------------------


def test_dashboard_front_desk_sees_all_doctors(
    api: TestClient, receptionist: Staff, doctor: Staff, doctor2: Staff, patient: Patient
) -> None:
    book(api, receptionist, patient, doctor2, clinic_time(TUESDAY, 9))
    book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 8, 30))
    book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 16, 45))  # 22:45Z, same day
    book(api, receptionist, patient, doctor, clinic_time(date(2030, 1, 9), 8))  # other day

    res = api.get("/appointments", params={"date": "2030-01-08"}, headers=receptionist.headers)
    assert res.status_code == 200
    rows = res.json()
    assert [r["start_at"] for r in rows] == [
        "2030-01-08T14:30:00Z",
        "2030-01-08T15:00:00Z",
        "2030-01-08T22:45:00Z",
    ]
    filtered = api.get(
        "/appointments",
        params={"date": "2030-01-08", "doctor_id": doctor2.id},
        headers=receptionist.headers,
    )
    assert [r["doctor_id"] for r in filtered.json()] == [doctor2.id]


def test_dashboard_doctor_sees_only_own_day(
    api: TestClient, receptionist: Staff, doctor: Staff, doctor2: Staff, patient: Patient
) -> None:
    mine = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    theirs = book(api, receptionist, patient, doctor2, clinic_time(TUESDAY, 9))
    res = api.get("/appointments", params={"date": "2030-01-08"}, headers=doctor.headers)
    assert [r["id"] for r in res.json()] == [mine["id"]]
    other = api.get(
        "/appointments",
        params={"date": "2030-01-08", "doctor_id": doctor2.id},
        headers=doctor.headers,
    )
    assert other.status_code == 403
    assert api.get(f"/appointments/{theirs['id']}", headers=doctor.headers).status_code == 404
    assert api.get(f"/appointments/{mine['id']}", headers=doctor.headers).status_code == 200


def test_dashboard_includes_cancelled_with_status(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
    api.post(
        f"/appointments/{appt['id']}/cancel", json={"reason": "x"}, headers=receptionist.headers
    )
    rows = api.get(
        "/appointments", params={"date": "2030-01-08"}, headers=receptionist.headers
    ).json()
    assert [r["status"] for r in rows] == ["CANCELLED"]


def test_dashboard_requires_a_date(api: TestClient, receptionist: Staff) -> None:
    assert api.get("/appointments", headers=receptionist.headers).status_code == 422


def test_booking_logs_no_patient_fields(
    api: TestClient,
    receptionist: Staff,
    doctor: Staff,
    patient: Patient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        appt = book(api, receptionist, patient, doctor, clinic_time(TUESDAY, 9))
        api.post(
            f"/appointments/{appt['id']}/reschedule",
            json={"start_at": clinic_time(TUESDAY, 10)},
            headers=receptionist.headers,
        )
        api.post(
            f"/appointments/{appt['id']}/cancel", json={"reason": "x"}, headers=receptionist.headers
        )
    assert "appointment created" in caplog.text and "appointment cancelled" in caplog.text
    for r in caplog.records:
        blob = r.getMessage() + str(getattr(r, "meta", ""))
        assert "Synthia" not in blob and "Fakerson" not in blob and "555" not in blob
