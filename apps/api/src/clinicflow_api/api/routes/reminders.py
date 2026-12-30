from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from clinicflow_api.api.deps import AdminOnly, DbSession, FrontDesk, Now
from clinicflow_api.models import Notification
from clinicflow_api.schemas import NotificationOut, ReminderRunOut
from clinicflow_api.services.reminders import MockSender, get_sender, send_due_reminders

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.post("/run", response_model=ReminderRunOut)
def run_reminders(
    _: FrontDesk,
    db: DbSession,
    now: Now,
    sender: Annotated[MockSender, Depends(get_sender)],
) -> ReminderRunOut:
    """Send due reminders (24 h ahead) through the mock sender. Safe to call repeatedly:
    each appointment gets at most one reminder per channel. Call it from a scheduler
    (e.g. every 15 min) or with the button on the dashboard."""
    result = send_due_reminders(db, sender, now)
    return ReminderRunOut(appointments=result.appointments, sent=result.sent)


@router.get("/sent", response_model=list[NotificationOut])
def list_sent(_: AdminOnly, db: DbSession) -> list[Notification]:
    """The last 200 reminders handed to the mock sender (no message contents)."""
    return list(db.scalars(select(Notification).order_by(Notification.id.desc()).limit(200)))
