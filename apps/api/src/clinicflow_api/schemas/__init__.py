"""Pydantic request/response schemas (the API contract exported to OpenAPI)."""

from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from clinicflow_api.models import AppointmentStatus, NotificationChannel, Role, VisitType


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str


class _In(BaseModel):
    """Base for request bodies: trim strings, reject unknown fields."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 ()\-.]{7,30}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


# --- auth / users ---------------------------------------------------------------------------


class LoginRequest(_In):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class UserOut(_Out):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - token scheme name, not a secret
    expires_in: int = Field(description="Seconds until the token expires")
    user: UserOut


class UserCreate(_In):
    email: Email
    full_name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    role: Role
    password: Annotated[str, StringConstraints(min_length=8, max_length=128)]


class DoctorOut(_Out):
    id: int
    full_name: str


# --- availability / slots -------------------------------------------------------------------


class AvailabilityDay(_In):
    weekday: int = Field(ge=1, le=7, description="ISO weekday: 1 = Monday ... 7 = Sunday")
    start_time: time = Field(description="Clinic local time (America/Chicago)")
    end_time: time = Field(description="Clinic local time (America/Chicago)")


class AvailabilityUpdate(_In):
    days: list[AvailabilityDay] = Field(
        max_length=7, description="Replaces the whole week; a missing weekday = not working"
    )


class AvailabilityOut(BaseModel):
    doctor_id: int
    days: list[AvailabilityDay]


class SlotsOut(BaseModel):
    doctor_id: int
    date: date
    visit_type: VisitType
    slots: list[datetime] = Field(description="Free start times (UTC)")


# --- patients / intake ----------------------------------------------------------------------


class PatientCreate(_In):
    first_name: Name
    last_name: Name
    date_of_birth: date
    phone: Phone | None = None
    email: Email | None = None


class PatientUpdate(_In):
    first_name: Name | None = None
    last_name: Name | None = None
    date_of_birth: date | None = None
    phone: Phone | None = None
    email: Email | None = None


class PatientOut(_Out):
    id: int
    first_name: str
    last_name: str
    date_of_birth: date
    phone: str | None
    email: str | None
    has_intake: bool


class IntakeIn(_In):
    reason_for_visit: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    allergies: LongText | None = None
    medications: LongText | None = None
    emergency_contact_name: Annotated[str, StringConstraints(max_length=200)] | None = None
    emergency_contact_phone: Phone | None = None


class IntakeOut(_Out):
    patient_id: int
    reason_for_visit: str
    allergies: str | None
    medications: str | None
    emergency_contact_name: str | None
    emergency_contact_phone: str | None
    updated_at: datetime


# --- appointments ---------------------------------------------------------------------------


class AppointmentCreate(_In):
    patient_id: int
    doctor_id: int
    visit_type: VisitType
    start_at: AwareDatetime = Field(description="Must include a UTC offset")


class AppointmentReschedule(_In):
    start_at: AwareDatetime
    doctor_id: int | None = Field(default=None, description="Omit to keep the same doctor")
    visit_type: VisitType | None = Field(default=None, description="Omit to keep the same type")


class AppointmentCancel(_In):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AppointmentOut(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    doctor_id: int
    doctor_name: str
    visit_type: VisitType
    start_at: datetime
    end_at: datetime
    status: AppointmentStatus
    cancel_reason: str | None
    cancelled_at: datetime | None
    late_cancellation: bool
    reminder_sent: bool


# --- reminders ------------------------------------------------------------------------------


class ReminderRunOut(BaseModel):
    appointments: int = Field(description="Appointments that got at least one new reminder")
    sent: int = Field(description="Messages handed to the mock sender")


class NotificationOut(_Out):
    id: int
    appointment_id: int
    channel: NotificationChannel
    kind: str
    sent_at: datetime
