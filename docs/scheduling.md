# Scheduling, intake and reminders (CLIN-101)

How ClinicFlow books appointments for the (fictional) Maple Grove Family Clinic. The
decisions behind these rules are recorded in
[tickets/inbox/CLIN-101.md](tickets/inbox/CLIN-101.md#decisions-open-questions-answered-by-the-human-2026-12-24).

## Clinic rules

| Rule | Value |
| --- | --- |
| Time zone | `America/Chicago`. The API stores and returns UTC; the web app shows clinic time. |
| Opening hours | Mon–Fri 08:00–17:00, Sat 09:00–13:00, closed Sun |
| Booking grid | Start times every 15 minutes |
| Visit types | `STANDARD` = 15 min, `NEW_PATIENT` = 30 min (one appointment covering the whole range) |
| Doctor hours | One working range per weekday, inside opening hours, on the 15-minute grid |
| Double-booking | Impossible: a doctor's `BOOKED` appointments may not overlap (back-to-back is fine) |
| Cancellation | Reason required. Less than 24 h before the start → flagged `late_cancellation` |
| Past appointments | Cannot be booked, rescheduled or cancelled |
| Reminders | One per appointment, 24 h ahead, by email and SMS (each channel the patient has), mock sender only |

Rules live in `apps/api/src/clinicflow_api/core/clinic.py`.

### How double-booking is prevented

1. The UI only offers free times (`GET /doctors/{id}/slots`).
2. The API checks for overlaps before writing and answers `409 Conflict`.
3. The database has the final word: the exclusion constraint `ex_appointments_no_overlap`
   (`EXCLUDE USING gist (doctor_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&) WHERE
   status = 'BOOKED'`) rejects overlaps even when two requests race. The API turns that
   error into the same `409`.

## Who can do what

| Action | ADMIN | RECEPTIONIST | DOCTOR |
| --- | --- | --- | --- |
| Log in, see own profile | ✔ | ✔ | ✔ |
| Manage staff accounts (`/users`) | ✔ | | |
| View doctors, availability, free slots | ✔ | ✔ | ✔ |
| Edit availability | any doctor | | own only |
| Register / edit patients, fill intake | ✔ | ✔ | |
| Search / view patients and intake | ✔ | ✔ | ✔ |
| Book / reschedule / cancel | ✔ | ✔ | |
| Daily dashboard | all doctors (filterable) | all doctors (filterable) | own day only |
| Send due reminders | ✔ | ✔ | |
| List sent reminders | ✔ | | |

Every route except `GET /health` and `POST /auth/login` needs a bearer token
(`401` without one, `403` for the wrong role). A test checks this for every route in the
OpenAPI spec.

## API

Full contract: `/docs` on the running API, or `packages/api-types/openapi.json`.

| Method + path | Purpose |
| --- | --- |
| `POST /auth/login` | Email + password → JWT (HS256, expires after `JWT_EXPIRE_MINUTES`, default 60) |
| `GET /auth/me` | The logged-in user |
| `GET, POST /users` | List / create staff (ADMIN) |
| `GET /doctors` | Active doctors |
| `GET, PUT /doctors/{id}/availability` | Weekly hours; `PUT` replaces the whole week |
| `GET /doctors/{id}/slots?date=&visit_type=` | Free start times for a clinic-local day |
| `GET /patients?q=` | Search by name or phone (max 50) |
| `POST /patients`, `GET, PATCH /patients/{id}` | Register, view, edit |
| `GET, PUT /patients/{id}/intake` | Intake form; `PUT` creates or replaces it |
| `GET /appointments?date=&doctor_id=` | Daily dashboard (clinic-local day) |
| `POST /appointments` | Book (`start_at` must carry a UTC offset) |
| `GET /appointments/{id}` | One appointment |
| `POST /appointments/{id}/reschedule` | New `start_at`; optional new `doctor_id` / `visit_type` |
| `POST /appointments/{id}/cancel` | `reason` required |
| `POST /reminders/run` | Send due reminders; safe to repeat |
| `GET /reminders/sent` | Last 200 reminders sent (ADMIN) |

## Intake form

Reason for visit is required. Allergies, current medications and emergency contact
(name + phone) are optional. One current form per patient, entered by the front desk;
saving again replaces it.

## Reminders (mock)

`POST /reminders/run` finds `BOOKED` appointments starting in the next 24 h and hands
one message per channel (email if the patient has an email, SMS if they have a phone) to
`MockSender`, which keeps messages in memory and logs only the appointment ID and
channel. Each send is recorded in `notifications`, with a unique constraint per
appointment + channel, so repeated runs never send twice. Rescheduling clears the
record so a reminder goes out for the new time. Cancelled appointments get none.

In the MVP the run is started from the dashboard button ("Send due reminders") or by
calling the endpoint from a scheduler (e.g. every 15 minutes). No real email/SMS
provider is connected.

## Audit log and privacy

Booking, rescheduling and cancelling each write an `audit_log` row (actor, action,
appointment ID, and before/after doctor, visit type and time) in the same transaction as
the change. Audit details and application logs hold IDs and times only — never patient
names, phone numbers, emails, dates of birth or intake answers. Tests check this.

## Demo data

`npm run db:seed` creates the fictional staff from the clinic profile, gives each doctor
the clinic opening hours, and adds three fake patients. It is idempotent and refuses to
run when `APP_ENV=production`. The E2E suite runs it automatically.
