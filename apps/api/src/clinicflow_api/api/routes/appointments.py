from collections.abc import Sequence
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from clinicflow_api.api.deps import AnyStaff, DbSession, FrontDesk, Now
from clinicflow_api.models import Appointment, Notification, Role, User
from clinicflow_api.schemas import (
    AppointmentCancel,
    AppointmentCreate,
    AppointmentOut,
    AppointmentReschedule,
)
from clinicflow_api.services import scheduling
from clinicflow_api.services.scheduling import SchedulingError

router = APIRouter(prefix="/appointments", tags=["appointments"])


def _fail(exc: SchedulingError) -> HTTPException:
    return HTTPException(exc.status, exc.message)


def _out(db: DbSession, appts: Sequence[Appointment]) -> list[AppointmentOut]:
    ids = [a.id for a in appts]
    reminded = set(
        db.scalars(select(Notification.appointment_id).where(Notification.appointment_id.in_(ids)))
    )
    return [
        AppointmentOut(
            id=a.id,
            patient_id=a.patient_id,
            patient_name=f"{a.patient.first_name} {a.patient.last_name}",
            doctor_id=a.doctor_id,
            doctor_name=a.doctor.full_name,
            visit_type=a.visit_type,
            start_at=a.start_at,
            end_at=a.end_at,
            status=a.status,
            cancel_reason=a.cancel_reason,
            cancelled_at=a.cancelled_at,
            late_cancellation=a.late_cancellation,
            reminder_sent=a.id in reminded,
        )
        for a in appts
    ]


def _one(db: DbSession, appt: Appointment) -> AppointmentOut:
    db.refresh(appt)
    return _out(db, [appt])[0]


def _visible(user: User, appt: Appointment) -> None:
    if user.role == Role.DOCTOR and appt.doctor_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appointment not found")


@router.get("", response_model=list[AppointmentOut])
def daily_dashboard(
    user: AnyStaff,
    db: DbSession,
    day: Annotated[date, Query(alias="date", description="Clinic-local day (YYYY-MM-DD)")],
    doctor_id: int | None = None,
) -> list[AppointmentOut]:
    """One day's appointments. A DOCTOR sees only their own; front desk sees all doctors,
    optionally filtered by `doctor_id` (CLIN-101 Q4)."""
    if user.role == Role.DOCTOR:
        if doctor_id is not None and doctor_id != user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Doctors can only view their own day")
        doctor_id = user.id
    return _out(db, scheduling.list_for_day(db, day, doctor_id))


@router.post("", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def book_appointment(
    body: AppointmentCreate, user: FrontDesk, db: DbSession, now: Now
) -> AppointmentOut:
    try:
        appt = scheduling.book(
            db,
            user,
            patient_id=body.patient_id,
            doctor_id=body.doctor_id,
            visit_type=body.visit_type,
            start_at=body.start_at,
            now=now,
        )
    except SchedulingError as exc:
        raise _fail(exc) from None
    return _one(db, appt)


@router.get("/{appointment_id}", response_model=AppointmentOut)
def get_appointment(appointment_id: int, user: AnyStaff, db: DbSession) -> AppointmentOut:
    try:
        appt = scheduling.get_appointment(db, appointment_id)
    except SchedulingError as exc:
        raise _fail(exc) from None
    _visible(user, appt)
    return _out(db, [appt])[0]


@router.post("/{appointment_id}/reschedule", response_model=AppointmentOut)
def reschedule_appointment(
    appointment_id: int, body: AppointmentReschedule, user: FrontDesk, db: DbSession, now: Now
) -> AppointmentOut:
    try:
        appt = scheduling.get_appointment(db, appointment_id)
        appt = scheduling.reschedule(
            db,
            user,
            appt,
            start_at=body.start_at,
            doctor_id=body.doctor_id,
            visit_type=body.visit_type,
            now=now,
        )
    except SchedulingError as exc:
        db.rollback()
        raise _fail(exc) from None
    return _one(db, appt)


@router.post("/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel_appointment(
    appointment_id: int, body: AppointmentCancel, user: FrontDesk, db: DbSession, now: Now
) -> AppointmentOut:
    try:
        appt = scheduling.get_appointment(db, appointment_id)
        appt = scheduling.cancel(db, user, appt, reason=body.reason, now=now)
    except SchedulingError as exc:
        raise _fail(exc) from None
    return _one(db, appt)
