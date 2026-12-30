"""Seed SYNTHETIC demo data: python -m clinicflow_api.seed

Creates the fictional Maple Grove Family Clinic staff (CLIN-101 clinic profile), each
doctor's weekly hours (= clinic opening hours) and a few fake patients. Idempotent: rows
that already exist are left alone. Refuses to run when APP_ENV=production.

Every staff account gets the password in SEED_PASSWORD (default below, for local dev and
tests only - these accounts and people are not real).
"""

import os
import sys
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from clinicflow_api.core.clinic import OPENING_HOURS
from clinicflow_api.core.config import get_settings
from clinicflow_api.core.security import hash_password
from clinicflow_api.db import get_engine
from clinicflow_api.models import Availability, Intake, Patient, Role, User

DEFAULT_SEED_PASSWORD = "clinicflow-demo"  # noqa: S105 - synthetic local demo accounts only

STAFF: list[tuple[str, str, Role]] = [
    ("admin@maplegrove.test", "Priya Natarajan", Role.ADMIN),
    ("aisha.rahman@maplegrove.test", "Dr. Aisha Rahman", Role.DOCTOR),
    ("tom.becker@maplegrove.test", "Dr. Tom Becker", Role.DOCTOR),
    ("lucia.moreno@maplegrove.test", "Dr. Lucia Moreno", Role.DOCTOR),
    ("front1@maplegrove.test", "Jordan Ellis", Role.RECEPTIONIST),
    ("front2@maplegrove.test", "Sam Okafor", Role.RECEPTIONIST),
]

# Fake people. Phone numbers use the reserved fictional 555-01xx range.
PATIENTS: list[tuple[str, str, date, str, str]] = [
    ("Avery", "Testpatient", date(1985, 3, 14), "+1 312 555 0101", "avery@example.test"),
    ("Blake", "Samplesmith", date(1972, 11, 2), "+1 312 555 0102", "blake@example.test"),
    ("Casey", "Fakename", date(2016, 6, 30), "+1 312 555 0103", "casey.parent@example.test"),
]


def seed(db: Session, password: str) -> None:
    users: dict[str, User] = {}
    for email, name, role in STAFF:
        user = db.scalars(select(User).where(User.email == email)).first()
        if user is None:
            user = User(
                email=email, full_name=name, role=role, password_hash=hash_password(password)
            )
            db.add(user)
            db.flush()
        users[email] = user

    for user in users.values():
        if user.role != Role.DOCTOR:
            continue
        has_hours = db.scalars(select(Availability).where(Availability.doctor_id == user.id))
        if has_hours.first() is None:
            db.add_all(
                Availability(doctor_id=user.id, weekday=wd, start_time=s, end_time=e)
                for wd, (s, e) in OPENING_HOURS.items()
            )

    front_desk = users["front1@maplegrove.test"]
    for first, last, dob, phone, email in PATIENTS:
        exists = db.scalars(
            select(Patient).where(Patient.first_name == first, Patient.last_name == last)
        ).first()
        if exists is None:
            p = Patient(
                first_name=first,
                last_name=last,
                date_of_birth=dob,
                phone=phone,
                email=email,
                created_by_id=front_desk.id,
            )
            p.intake = Intake(
                reason_for_visit="Annual check-up",
                allergies="None known",
                updated_by_id=front_desk.id,
            )
            db.add(p)
    db.commit()


def main() -> None:
    if get_settings().env == "production":
        sys.exit("Refusing to seed demo data when APP_ENV=production")
    with Session(get_engine()) as db:
        seed(db, os.environ.get("SEED_PASSWORD", DEFAULT_SEED_PASSWORD))


if __name__ == "__main__":
    main()
