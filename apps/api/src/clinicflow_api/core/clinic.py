"""Clinic-wide scheduling rules (Maple Grove Family Clinic - fictional, CLIN-101)."""

from datetime import time, timedelta
from zoneinfo import ZoneInfo

CLINIC_TZ = ZoneInfo("America/Chicago")

# Bookable start times fall on this grid (clinic local time).
SLOT_MINUTES = 15

# Opening hours by ISO weekday (Mon=1 ... Sun=7). Sunday closed.
OPENING_HOURS: dict[int, tuple[time, time]] = {
    1: (time(8, 0), time(17, 0)),
    2: (time(8, 0), time(17, 0)),
    3: (time(8, 0), time(17, 0)),
    4: (time(8, 0), time(17, 0)),
    5: (time(8, 0), time(17, 0)),
    6: (time(9, 0), time(13, 0)),
}

VISIT_MINUTES = {"STANDARD": 15, "NEW_PATIENT": 30}

# Cancelling less than this long before the start is flagged as a late cancellation.
LATE_CANCEL_WINDOW = timedelta(hours=24)

# Reminders are sent for appointments starting within this window.
REMINDER_LEAD = timedelta(hours=24)
