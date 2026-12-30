from datetime import date

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from clinicflow_api.api.deps import AdminOrDoctor, AnyStaff, DbSession, Now
from clinicflow_api.models import Role, User, VisitType
from clinicflow_api.schemas import (
    AvailabilityDay,
    AvailabilityOut,
    AvailabilityUpdate,
    DoctorOut,
    SlotsOut,
)
from clinicflow_api.services import scheduling
from clinicflow_api.services.scheduling import DayHours, SchedulingError

router = APIRouter(prefix="/doctors", tags=["doctors"])


def _fail(exc: SchedulingError) -> HTTPException:
    return HTTPException(exc.status, exc.message)


@router.get("", response_model=list[DoctorOut])
def list_doctors(_: AnyStaff, db: DbSession) -> list[User]:
    return list(
        db.scalars(
            select(User).where(User.role == Role.DOCTOR, User.is_active).order_by(User.full_name)
        )
    )


def _availability_out(db: DbSession, doctor_id: int) -> AvailabilityOut:
    return AvailabilityOut(
        doctor_id=doctor_id,
        days=[
            AvailabilityDay(weekday=a.weekday, start_time=a.start_time, end_time=a.end_time)
            for a in scheduling.get_availability(db, doctor_id)
        ],
    )


@router.get("/{doctor_id}/availability", response_model=AvailabilityOut)
def get_availability(doctor_id: int, _: AnyStaff, db: DbSession) -> AvailabilityOut:
    try:
        scheduling.get_doctor(db, doctor_id)
    except SchedulingError as exc:
        raise _fail(exc) from None
    return _availability_out(db, doctor_id)


@router.put("/{doctor_id}/availability", response_model=AvailabilityOut)
def put_availability(
    doctor_id: int, body: AvailabilityUpdate, user: AdminOrDoctor, db: DbSession
) -> AvailabilityOut:
    # ADMIN edits anyone's hours; a DOCTOR only their own (CLIN-101 Q2).
    if user.role == Role.DOCTOR and user.id != doctor_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Doctors can only edit their own hours")
    try:
        scheduling.get_doctor(db, doctor_id)
        scheduling.set_availability(
            db, doctor_id, [DayHours(d.weekday, d.start_time, d.end_time) for d in body.days]
        )
    except SchedulingError as exc:
        db.rollback()
        raise _fail(exc) from None
    db.commit()
    return _availability_out(db, doctor_id)


@router.get("/{doctor_id}/slots", response_model=SlotsOut)
def get_slots(
    doctor_id: int,
    date: date,
    _: AnyStaff,
    db: DbSession,
    now: Now,
    visit_type: VisitType = VisitType.STANDARD,
) -> SlotsOut:
    try:
        scheduling.get_doctor(db, doctor_id)
    except SchedulingError as exc:
        raise _fail(exc) from None
    return SlotsOut(
        doctor_id=doctor_id,
        date=date,
        visit_type=visit_type,
        slots=scheduling.free_slots(db, doctor_id, date, visit_type, now),
    )
