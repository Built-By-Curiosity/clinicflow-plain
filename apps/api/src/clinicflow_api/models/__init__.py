"""SQLAlchemy models. Every model module is imported here so Alembic autogenerate sees it."""

from clinicflow_api.models.base import Base
from clinicflow_api.models.entities import (
    Appointment,
    AppointmentStatus,
    AuditLog,
    Availability,
    Intake,
    Notification,
    NotificationChannel,
    Patient,
    Role,
    User,
    VisitType,
)

__all__ = [
    "Appointment",
    "AppointmentStatus",
    "AuditLog",
    "Availability",
    "Base",
    "Intake",
    "Notification",
    "NotificationChannel",
    "Patient",
    "Role",
    "User",
    "VisitType",
]
