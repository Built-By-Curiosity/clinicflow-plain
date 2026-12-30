from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import or_, select

from clinicflow_api.api.deps import AnyStaff, DbSession, FrontDesk, Now
from clinicflow_api.core.logging import get_logger
from clinicflow_api.models import Intake, Patient
from clinicflow_api.schemas import IntakeIn, IntakeOut, PatientCreate, PatientOut, PatientUpdate

router = APIRouter(prefix="/patients", tags=["patients"])
log = get_logger(__name__)


def _out(p: Patient) -> PatientOut:
    return PatientOut(
        id=p.id,
        first_name=p.first_name,
        last_name=p.last_name,
        date_of_birth=p.date_of_birth,
        phone=p.phone,
        email=p.email,
        has_intake=p.intake is not None,
    )


def _get(db: DbSession, patient_id: int) -> Patient:
    p = db.get(Patient, patient_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    return p


def _check_dob(p: PatientCreate | PatientUpdate, now: Now) -> None:
    if p.date_of_birth is not None and p.date_of_birth > now.date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Date of birth is in the future")


@router.get("", response_model=list[PatientOut])
def search_patients(
    _: AnyStaff,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100, description="Name or phone")] = None,
) -> list[PatientOut]:
    stmt = select(Patient).order_by(Patient.last_name, Patient.first_name).limit(50)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Patient.first_name.ilike(like),
                Patient.last_name.ilike(like),
                (Patient.first_name + " " + Patient.last_name).ilike(like),
                Patient.phone.ilike(like),
            )
        )
    return [_out(p) for p in db.scalars(stmt)]


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def register_patient(body: PatientCreate, user: FrontDesk, db: DbSession, now: Now) -> PatientOut:
    _check_dob(body, now)
    p = Patient(**body.model_dump(), created_by_id=user.id)
    db.add(p)
    db.commit()
    log.info("patient registered", extra={"meta": {"patient_id": p.id, "actor_id": user.id}})
    return _out(p)


@router.get("/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: int, _: AnyStaff, db: DbSession) -> PatientOut:
    return _out(_get(db, patient_id))


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: int, body: PatientUpdate, user: FrontDesk, db: DbSession, now: Now
) -> PatientOut:
    p = _get(db, patient_id)
    _check_dob(body, now)
    changes = body.model_dump(exclude_unset=True)
    for required in ("first_name", "last_name", "date_of_birth"):
        if required in changes and changes[required] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{required} is required")
    for k, v in changes.items():
        setattr(p, k, v)
    db.commit()
    log.info("patient updated", extra={"meta": {"patient_id": p.id, "actor_id": user.id}})
    return _out(p)


@router.get("/{patient_id}/intake", response_model=IntakeOut)
def get_intake(patient_id: int, _: AnyStaff, db: DbSession) -> Intake:
    p = _get(db, patient_id)
    if p.intake is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No intake form for this patient")
    return p.intake


@router.put("/{patient_id}/intake", response_model=IntakeOut)
def put_intake(patient_id: int, body: IntakeIn, user: FrontDesk, db: DbSession) -> Intake:
    """Create or replace the patient's intake form (entered by the front desk)."""
    p = _get(db, patient_id)
    data = body.model_dump()
    if p.intake is None:
        p.intake = Intake(**data, updated_by_id=user.id)
    else:
        for k, v in data.items():
            setattr(p.intake, k, v)
        p.intake.updated_by_id = user.id
    db.commit()
    db.refresh(p.intake)
    log.info("intake saved", extra={"meta": {"patient_id": p.id, "actor_id": user.id}})
    return p.intake
