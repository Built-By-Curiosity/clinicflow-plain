"""Appointment reminders through a MOCK sender (no real email/SMS provider - CLIN-101).

Rule: one reminder per appointment, 24 h before the start, on email and on SMS (each channel
the patient has contact details for). A unique constraint makes sending idempotent.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from clinicflow_api.core.clinic import CLINIC_TZ, REMINDER_LEAD
from clinicflow_api.core.logging import get_logger
from clinicflow_api.models import Appointment, AppointmentStatus, Notification, NotificationChannel

log = get_logger(__name__)

REMINDER_KIND = "REMINDER_24H"


@dataclass(frozen=True)
class OutboundMessage:
    appointment_id: int
    channel: NotificationChannel
    to: str
    body: str


@dataclass
class MockSender:
    """Keeps messages in memory instead of sending them. Logs IDs only, never contents."""

    outbox: list[OutboundMessage] = field(default_factory=list)

    def send(self, message: OutboundMessage) -> None:
        self.outbox.append(message)
        log.info(
            "mock reminder sent",
            extra={
                "meta": {"appointment_id": message.appointment_id, "channel": message.channel.value}
            },
        )


_sender = MockSender()


def get_sender() -> MockSender:
    return _sender


@dataclass(frozen=True)
class RunResult:
    appointments: int
    sent: int


def send_due_reminders(db: Session, sender: MockSender, now: datetime) -> RunResult:
    """Send reminders for booked appointments that start within the next 24 h."""
    due = db.scalars(
        select(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.doctor))
        .where(
            Appointment.status == AppointmentStatus.BOOKED,
            Appointment.start_at > now,
            Appointment.start_at <= now + REMINDER_LEAD,
        )
        .order_by(Appointment.start_at)
    ).all()
    already = {
        (a, c)
        for a, c in db.execute(
            select(Notification.appointment_id, Notification.channel).where(
                Notification.appointment_id.in_([a.id for a in due]),
                Notification.kind == REMINDER_KIND,
            )
        )
    }
    touched = 0
    outgoing: list[OutboundMessage] = []
    for appt in due:
        local = appt.start_at.astimezone(CLINIC_TZ)
        body = (
            f"Reminder: you have an appointment with {appt.doctor.full_name} at Maple Grove "
            f"Family Clinic on {local:%a %b %d} at {local:%I:%M %p}."
        )
        targets = [
            (NotificationChannel.EMAIL, appt.patient.email),
            (NotificationChannel.SMS, appt.patient.phone),
        ]
        new = [(ch, to) for ch, to in targets if to and (appt.id, ch) not in already]
        for ch, to in new:
            db.add(
                Notification(appointment_id=appt.id, channel=ch, kind=REMINDER_KIND, sent_at=now)
            )
            outgoing.append(OutboundMessage(appointment_id=appt.id, channel=ch, to=to, body=body))
        if new:
            touched += 1
    # Record first, then send: a failed commit never leaves an unrecorded message sent.
    db.commit()
    for message in outgoing:
        sender.send(message)
    return RunResult(appointments=touched, sent=len(outgoing))
