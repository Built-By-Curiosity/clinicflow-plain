"""Availability, free slots, and booking / rescheduling / cancelling appointments.

Double-booking is prevented twice: a friendly pre-check here, and the database exclusion
constraint `ex_appointments_no_overlap`, which also holds under concurrent requests.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from clinicflow_api.core.clinic import (
    CLINIC_TZ,
    LATE_CANCEL_WINDOW,
    OPENING_HOURS,
    SLOT_MINUTES,
    VISIT_MINUTES,
)
from clinicflow_api.core.logging import get_logger
from clinicflow_api.models import (
    Appointment,
    AppointmentStatus,
    AuditLog,
    Availability,
    Notification,
    Patient,
    Role,
    User,
    VisitType,
)

log = get_logger(__name__)

_EXCLUSION_VIOLATION = "23P01"


class SchedulingError(Exception):
    """A business-rule failure. `status` is the HTTP status the route should return."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


class NotFound(SchedulingError):
    def __init__(self, what: str) -> None:
        super().__init__(f"{what} not found", 404)


class Conflict(SchedulingError):
    def __init__(self, message: str) -> None:
        super().__init__(message, 409)


# --- availability ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DayHours:
    weekday: int
    start_time: time
    end_time: time


def get_doctor(db: Session, doctor_id: int) -> User:
    doctor = db.get(User, doctor_id)
    if doctor is None or doctor.role != Role.DOCTOR or not doctor.is_active:
        raise NotFound("Doctor")
    return doctor


def get_availability(db: Session, doctor_id: int) -> list[Availability]:
    return list(
        db.scalars(
            select(Availability)
            .where(Availability.doctor_id == doctor_id)
            .order_by(Availability.weekday)
        )
    )


def set_availability(db: Session, doctor_id: int, days: Sequence[DayHours]) -> None:
    """Replace a doctor's weekly hours. Each range must sit inside clinic opening hours."""
    seen: set[int] = set()
    for d in days:
        if d.weekday in seen:
            raise SchedulingError(f"Weekday {d.weekday} is listed more than once")
        seen.add(d.weekday)
        if d.start_time >= d.end_time:
            raise SchedulingError(f"Weekday {d.weekday}: start must be before end")
        opening = OPENING_HOURS.get(d.weekday)
        if opening is None:
            raise SchedulingError(f"Weekday {d.weekday}: the clinic is closed")
        if d.start_time < opening[0] or d.end_time > opening[1]:
            raise SchedulingError(
                f"Weekday {d.weekday}: hours must be within clinic opening hours "
                f"{opening[0]:%H:%M}-{opening[1]:%H:%M}"
            )
        for t in (d.start_time, d.end_time):
            if t.minute % SLOT_MINUTES or t.second or t.microsecond:
                raise SchedulingError(f"Times must be on a {SLOT_MINUTES}-minute boundary")
    db.execute(delete(Availability).where(Availability.doctor_id == doctor_id))
    db.add_all(
        Availability(
            doctor_id=doctor_id, weekday=d.weekday, start_time=d.start_time, end_time=d.end_time
        )
        for d in days
    )
    db.flush()


# --- slots ----------------------------------------------------------------------------------


def visit_length(visit_type: VisitType) -> timedelta:
    return timedelta(minutes=VISIT_MINUTES[visit_type.value])


def clinic_day_bounds(day: date) -> tuple[datetime, datetime]:
    """UTC start/end of a clinic-local calendar day."""
    start = datetime.combine(day, time(0), tzinfo=CLINIC_TZ)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=CLINIC_TZ)
    return start.astimezone(UTC), end.astimezone(UTC)


def _booked_ranges(
    db: Session, doctor_id: int, start: datetime, end: datetime, exclude_id: int | None = None
) -> list[tuple[datetime, datetime]]:
    q = select(Appointment.start_at, Appointment.end_at).where(
        Appointment.doctor_id == doctor_id,
        Appointment.status == AppointmentStatus.BOOKED,
        Appointment.start_at < end,
        Appointment.end_at > start,
    )
    if exclude_id is not None:
        q = q.where(Appointment.id != exclude_id)
    return [(s, e) for s, e in db.execute(q)]


def free_slots(
    db: Session, doctor_id: int, day: date, visit_type: VisitType, now: datetime
) -> list[datetime]:
    """Start times (UTC) on `day` where a `visit_type` visit fits the doctor's hours,
    overlaps no booked appointment, and is still in the future."""
    hours = next(
        (a for a in get_availability(db, doctor_id) if a.weekday == day.isoweekday()), None
    )
    if hours is None:
        return []
    length = visit_length(visit_type)
    step = timedelta(minutes=SLOT_MINUTES)
    cursor = datetime.combine(day, hours.start_time, tzinfo=CLINIC_TZ)
    day_end = datetime.combine(day, hours.end_time, tzinfo=CLINIC_TZ)
    booked = _booked_ranges(db, doctor_id, cursor.astimezone(UTC), day_end.astimezone(UTC))
    slots: list[datetime] = []
    while cursor + length <= day_end:
        s, e = cursor.astimezone(UTC), (cursor + length).astimezone(UTC)
        if s > now and not any(bs < e and be > s for bs, be in booked):
            slots.append(s)
        cursor += step
    return slots


def _check_bookable(
    db: Session,
    doctor_id: int,
    start_at: datetime,
    visit_type: VisitType,
    now: datetime,
    exclude_id: int | None = None,
) -> datetime:
    """Validate a requested start; return its end (UTC)."""
    get_doctor(db, doctor_id)
    start_utc = start_at.astimezone(UTC)
    end_utc = start_utc + visit_length(visit_type)
    if start_utc <= now:
        raise SchedulingError("Appointments must be booked in the future")
    local_start = start_utc.astimezone(CLINIC_TZ)
    local_end = end_utc.astimezone(CLINIC_TZ)
    if local_start.minute % SLOT_MINUTES or local_start.second or local_start.microsecond:
        raise SchedulingError(f"Start time must be on a {SLOT_MINUTES}-minute boundary")
    hours = next(
        (a for a in get_availability(db, doctor_id) if a.weekday == local_start.isoweekday()),
        None,
    )
    if (
        hours is None
        or local_end.date() != local_start.date()
        or local_start.time() < hours.start_time
        or local_end.time() > hours.end_time
    ):
        raise SchedulingError("The doctor is not available at that time")
    if _booked_ranges(db, doctor_id, start_utc, end_utc, exclude_id):
        raise Conflict("That time overlaps another appointment for this doctor")
    return end_utc


def _flush_or_conflict(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) == _EXCLUSION_VIOLATION:
            raise Conflict("That time overlaps another appointment for this doctor") from None
        raise


# --- audit ----------------------------------------------------------------------------------


def _audit(db: Session, actor: User, action: str, appt: Appointment, **details: object) -> None:
    # IDs, times and status only - never patient personal fields.
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            entity_type="appointment",
            entity_id=appt.id,
            details={
                k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in details.items()
            },
        )
    )


# --- book / reschedule / cancel -------------------------------------------------------------


def get_appointment(db: Session, appointment_id: int) -> Appointment:
    appt = db.get(Appointment, appointment_id)
    if appt is None:
        raise NotFound("Appointment")
    return appt


def book(
    db: Session,
    actor: User,
    *,
    patient_id: int,
    doctor_id: int,
    visit_type: VisitType,
    start_at: datetime,
    now: datetime,
) -> Appointment:
    if db.get(Patient, patient_id) is None:
        raise NotFound("Patient")
    end_at = _check_bookable(db, doctor_id, start_at, visit_type, now)
    appt = Appointment(
        patient_id=patient_id,
        doctor_id=doctor_id,
        visit_type=visit_type,
        start_at=start_at.astimezone(UTC),
        end_at=end_at,
        status=AppointmentStatus.BOOKED,
        created_by_id=actor.id,
    )
    db.add(appt)
    _flush_or_conflict(db)
    _audit(
        db,
        actor,
        "APPOINTMENT_CREATED",
        appt,
        doctor_id=doctor_id,
        patient_id=patient_id,
        visit_type=visit_type.value,
        start_at=appt.start_at,
    )
    db.commit()
    log.info(
        "appointment created", extra={"meta": {"appointment_id": appt.id, "actor_id": actor.id}}
    )
    return appt


def reschedule(
    db: Session,
    actor: User,
    appt: Appointment,
    *,
    start_at: datetime,
    doctor_id: int | None,
    visit_type: VisitType | None,
    now: datetime,
) -> Appointment:
    if appt.status != AppointmentStatus.BOOKED:
        raise Conflict("Only booked appointments can be rescheduled")
    if appt.start_at <= now:
        raise Conflict("Past appointments cannot be rescheduled")
    new_doctor = doctor_id if doctor_id is not None else appt.doctor_id
    new_type = visit_type if visit_type is not None else appt.visit_type
    end_at = _check_bookable(db, new_doctor, start_at, new_type, now, exclude_id=appt.id)
    before = {
        "doctor_id": appt.doctor_id,
        "visit_type": appt.visit_type.value,
        "start_at": appt.start_at.isoformat(),
    }
    appt.doctor_id = new_doctor
    appt.visit_type = new_type
    appt.start_at = start_at.astimezone(UTC)
    appt.end_at = end_at
    # The reminder was for the old time: clear it so a new one goes out for the new time.
    db.execute(delete(Notification).where(Notification.appointment_id == appt.id))
    _flush_or_conflict(db)
    _audit(
        db,
        actor,
        "APPOINTMENT_RESCHEDULED",
        appt,
        before=before,
        after={
            "doctor_id": new_doctor,
            "visit_type": new_type.value,
            "start_at": appt.start_at.isoformat(),
        },
    )
    db.commit()
    log.info(
        "appointment rescheduled", extra={"meta": {"appointment_id": appt.id, "actor_id": actor.id}}
    )
    return appt


def cancel(
    db: Session, actor: User, appt: Appointment, *, reason: str, now: datetime
) -> Appointment:
    if appt.status != AppointmentStatus.BOOKED:
        raise Conflict("Appointment is already cancelled")
    if appt.start_at <= now:
        raise Conflict("Past appointments cannot be cancelled")
    appt.status = AppointmentStatus.CANCELLED
    appt.cancel_reason = reason
    appt.cancelled_at = now
    appt.late_cancellation = appt.start_at - now < LATE_CANCEL_WINDOW
    db.flush()
    _audit(db, actor, "APPOINTMENT_CANCELLED", appt, late_cancellation=appt.late_cancellation)
    db.commit()
    log.info(
        "appointment cancelled", extra={"meta": {"appointment_id": appt.id, "actor_id": actor.id}}
    )
    return appt


def list_for_day(db: Session, day: date, doctor_id: int | None) -> list[Appointment]:
    start, end = clinic_day_bounds(day)
    q = select(Appointment).where(Appointment.start_at >= start, Appointment.start_at < end)
    if doctor_id is not None:
        q = q.where(Appointment.doctor_id == doctor_id)
    return list(db.scalars(q.order_by(Appointment.start_at, Appointment.doctor_id)))
