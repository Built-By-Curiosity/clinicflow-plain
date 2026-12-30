from datetime import date

import pytest
from conftest import MakeStaff, Staff, clinic_time
from fastapi.testclient import TestClient

from clinicflow_api.models import Patient, Role

pytestmark = pytest.mark.db

MONDAY = date(2030, 1, 7)  # "today" on the pinned clock (06:00 clinic time)
TUESDAY = date(2030, 1, 8)
SATURDAY = date(2030, 1, 12)
SUNDAY = date(2030, 1, 13)

WEEK = [
    {"weekday": 1, "start_time": "09:00:00", "end_time": "12:00:00"},
    {"weekday": 3, "start_time": "13:00:00", "end_time": "17:00:00"},
]


def test_list_doctors(api: TestClient, receptionist: Staff, doctor: Staff, admin: Staff) -> None:
    res = api.get("/doctors", headers=receptionist.headers)
    assert res.status_code == 200
    ids = [d["id"] for d in res.json()]
    assert doctor.id in ids and admin.id not in ids


def test_any_staff_reads_availability(api: TestClient, receptionist: Staff, doctor: Staff) -> None:
    res = api.get(f"/doctors/{doctor.id}/availability", headers=receptionist.headers)
    assert res.status_code == 200
    assert [d["weekday"] for d in res.json()["days"]] == [1, 2, 3, 4, 5, 6]


def test_admin_replaces_any_doctors_week(api: TestClient, admin: Staff, doctor: Staff) -> None:
    res = api.put(f"/doctors/{doctor.id}/availability", json={"days": WEEK}, headers=admin.headers)
    assert res.status_code == 200
    assert res.json() == {"doctor_id": doctor.id, "days": WEEK}


def test_doctor_edits_only_own_week(api: TestClient, doctor: Staff, doctor2: Staff) -> None:
    own = api.put(f"/doctors/{doctor.id}/availability", json={"days": WEEK}, headers=doctor.headers)
    assert own.status_code == 200
    other = api.put(
        f"/doctors/{doctor2.id}/availability", json={"days": WEEK}, headers=doctor.headers
    )
    assert other.status_code == 403


def test_receptionist_cannot_edit_availability(
    api: TestClient, receptionist: Staff, doctor: Staff
) -> None:
    res = api.put(
        f"/doctors/{doctor.id}/availability", json={"days": WEEK}, headers=receptionist.headers
    )
    assert res.status_code == 403


@pytest.mark.parametrize(
    "day",
    [
        {"weekday": 1, "start_time": "07:00:00", "end_time": "12:00:00"},  # before opening
        {"weekday": 6, "start_time": "09:00:00", "end_time": "14:00:00"},  # Sat closes 13:00
        {"weekday": 7, "start_time": "09:00:00", "end_time": "12:00:00"},  # Sunday closed
        {"weekday": 2, "start_time": "12:00:00", "end_time": "09:00:00"},  # backwards
        {"weekday": 2, "start_time": "09:10:00", "end_time": "12:00:00"},  # off the 15' grid
        {"weekday": 8, "start_time": "09:00:00", "end_time": "12:00:00"},  # no such weekday
    ],
)
def test_invalid_hours_are_rejected(
    api: TestClient, admin: Staff, doctor: Staff, day: dict[str, object]
) -> None:
    res = api.put(f"/doctors/{doctor.id}/availability", json={"days": [day]}, headers=admin.headers)
    assert res.status_code == 422


def test_duplicate_weekday_rejected(api: TestClient, admin: Staff, doctor: Staff) -> None:
    res = api.put(
        f"/doctors/{doctor.id}/availability",
        json={"days": [WEEK[0], WEEK[0]]},
        headers=admin.headers,
    )
    assert res.status_code == 422


def test_availability_of_non_doctor_is_404(
    api: TestClient, admin: Staff, receptionist: Staff
) -> None:
    assert (
        api.get(f"/doctors/{receptionist.id}/availability", headers=admin.headers).status_code
        == 404
    )
    assert (
        api.get("/doctors/999999/slots?date=2030-01-08", headers=admin.headers).status_code == 404
    )


def test_slots_cover_working_hours_on_15_minute_grid(
    api: TestClient, receptionist: Staff, doctor: Staff
) -> None:
    res = api.get(f"/doctors/{doctor.id}/slots?date={TUESDAY}", headers=receptionist.headers)
    assert res.status_code == 200
    slots = res.json()["slots"]
    assert len(slots) == 36  # 08:00-17:00, every 15 minutes
    assert slots[0] == "2030-01-08T14:00:00Z"  # 08:00 Chicago
    assert slots[-1] == "2030-01-08T22:45:00Z"  # 16:45 Chicago (last 15' visit)


def test_new_patient_slots_need_30_minutes(
    api: TestClient, receptionist: Staff, doctor: Staff
) -> None:
    res = api.get(
        f"/doctors/{doctor.id}/slots?date={SATURDAY}&visit_type=NEW_PATIENT",
        headers=receptionist.headers,
    )
    slots = res.json()["slots"]
    assert len(slots) == 15  # Sat 09:00-13:00: starts 09:00 ... 12:30
    assert slots[-1] == "2030-01-12T18:30:00Z"


def test_no_slots_on_sunday(api: TestClient, receptionist: Staff, doctor: Staff) -> None:
    res = api.get(f"/doctors/{doctor.id}/slots?date={SUNDAY}", headers=receptionist.headers)
    assert res.json()["slots"] == []


def test_booked_times_are_not_offered(
    api: TestClient, receptionist: Staff, doctor: Staff, patient: Patient
) -> None:
    booked = api.post(
        "/appointments",
        json={
            "patient_id": patient.id,
            "doctor_id": doctor.id,
            "visit_type": "NEW_PATIENT",
            "start_at": clinic_time(TUESDAY, 9, 0),
        },
        headers=receptionist.headers,
    )
    assert booked.status_code == 201
    std = api.get(f"/doctors/{doctor.id}/slots?date={TUESDAY}", headers=receptionist.headers)
    starts = std.json()["slots"]
    assert "2030-01-08T15:00:00Z" not in starts and "2030-01-08T15:15:00Z" not in starts
    assert "2030-01-08T14:45:00Z" in starts and "2030-01-08T15:30:00Z" in starts
    new = api.get(
        f"/doctors/{doctor.id}/slots?date={TUESDAY}&visit_type=NEW_PATIENT",
        headers=receptionist.headers,
    )
    assert "2030-01-08T14:45:00Z" not in new.json()["slots"]  # 08:45-09:15 would overlap


def test_past_times_today_are_not_offered(
    api: TestClient, receptionist: Staff, make_staff: MakeStaff, admin: Staff
) -> None:
    # The pinned clock is Monday 06:00 clinic time: Monday 08:00-09:00 is still ahead,
    # last Monday is entirely in the past.
    doc = make_staff(Role.DOCTOR)
    day = [{"weekday": 1, "start_time": "08:00:00", "end_time": "09:00:00"}]
    api.put(f"/doctors/{doc.id}/availability", json={"days": day}, headers=admin.headers)
    today = api.get(f"/doctors/{doc.id}/slots?date={MONDAY}", headers=receptionist.headers)
    assert len(today.json()["slots"]) == 4
    last_week = api.get(f"/doctors/{doc.id}/slots?date=2029-12-31", headers=receptionist.headers)
    assert last_week.json()["slots"] == []
