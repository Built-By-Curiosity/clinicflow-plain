---
key: CLIN-101
type: epic
title: Appointment booking MVP
status: In Review
reporter: Clinic operations (mock)
priority: High
labels: [mvp, scheduling, intake]
source: drafted by agent from CLAUDE.md MVP scope + mock clinic profile; approved by human at intake gate
---

# CLIN-101: Appointment booking MVP

> **Mock data notice:** the clinic, people and numbers below are fictional, chosen to be
> realistic for a small outpatient clinic. No real patient data is used anywhere.

## Background

**Maple Grove Family Clinic** (fictional) is a small primary-care clinic. Today the
front desk books appointments with a paper diary and a shared spreadsheet. Because of this:

- double-bookings happen about 2–3 times a week, so patients wait or are sent away
- about 12% of patients don't show up, because nobody reminds them
- new patients fill in a paper intake form in the waiting room, and receptionists
  then type it in again by hand
- doctors can't see their day's schedule until they reach the front desk

## Clinic profile (mock)

| Item | Value |
| --- | --- |
| Location / time zone | Single site, `America/Chicago` |
| Opening hours | Mon–Fri 08:00–17:00, Sat 09:00–13:00, closed Sun |
| Staff | 1 practice manager (ADMIN), 3 doctors (DOCTOR), 2 receptionists (RECEPTIONIST) |
| Doctors | Dr. Aisha Rahman (family medicine), Dr. Tom Becker (family medicine), Dr. Lucia Moreno (pediatrics) |
| Visit lengths | Standard 15 min, new-patient 30 min |
| Volume | ~60 appointments/day, ~1,800 active patients |
| Bookings | Made by receptionists, by phone or in person; patients do **not** log in |

## Goal

Receptionists can register patients, capture intake, and book, reschedule or cancel
appointments against real doctor availability, with no double-booking possible.
Doctors and staff see the day's schedule at a glance. Patients get automatic reminders.

## In scope

1. Staff login with roles ADMIN, DOCTOR, RECEPTIONIST
2. Patient registration + digital intake form (filled in by the receptionist)
3. Doctor availability (working hours / bookable slots)
4. Book, reschedule, cancel an appointment, with double-booking prevented
5. Daily appointment dashboard
6. Reminder notifications (email/SMS) through a **mock** sender only

## Out of scope

Payments, insurance, billing; patient self-service portal / patient login; clinical notes,
EMR, HL7/FHIR; ML or decision support; multiple clinic sites; real email/SMS providers.

## Success measures (targets for the pilot)

- 0 double-bookings
- a receptionist can book a known patient in under 60 seconds
- no-show rate falls from 12% toward 8% (measured through mock reminder sends)
- intake is no longer typed in twice

## Compliance / safety

Synthetic data only. Bcrypt passwords, expiring JWTs, a role check on every route, an audit
log for appointment create/update/cancel, and no patient personal fields in logs.

## Open questions (to resolve before or during delivery)

- Q1. When are reminders sent: 24 h before, 2 h before, or both? Email, SMS, or both?
- Q2. Can a DOCTOR edit their own availability, or only an ADMIN or a receptionist?
- Q3. Cancellation rules: is a reason required? Is a late cancellation flagged?
- Q4. What does the dashboard show for each role (doctor = own day; front desk = all doctors)?
- Q5. Are walk-ins or double-length visits booked as one appointment or several slots?
- Q6. Which intake fields are required (reason for visit, allergies, medications,
  emergency contact, …)?

## Decisions (open questions answered by the human, 2026-12-24)

- Q1. One reminder per appointment, 24 h before the start, on email **and** SMS (each channel
  the patient has contact details for), through the mock sender.
- Q2. ADMIN can edit any doctor's availability; a DOCTOR can edit only their own.
  RECEPTIONIST has read access only.
- Q3. A cancellation reason is required. A cancellation less than 24 h before the start is
  flagged as a late cancellation.
- Q4. DOCTOR sees only their own day; ADMIN and RECEPTIONIST see all doctors, filterable by
  doctor.
- Q5. One appointment per visit: STANDARD = 15 min, NEW_PATIENT = 30 min, covering the whole
  range. Walk-ins are booked like any other appointment at a free time.
- Q6. Intake: reason for visit is required; allergies, current medications and emergency
  contact (name + phone) are optional.
- Delivery: one PR (API + web UI + tests + docs) on `plain/CLIN-101`.

## Activity

- 2026-12-24 — Drafted from CLAUDE.md MVP scope with mock clinic profile; approved by human
  at intake gate.
- 2026-12-24 — PLAIN track started on branch `plain/CLIN-101`. Status → In Progress.
  Open questions Q1–Q6 + delivery scope answered by the human (see Decisions).
- 2026-12-24 — Implemented API (auth/roles, users, patients + intake, availability + slots,
  appointments book/reschedule/cancel with DB-level no-overlap constraint, audit log, mock
  reminders, daily dashboard), migration `0001`, synthetic seed, React UI, docs
  (`docs/scheduling.md`, README). Tests: 97 pytest (API + unit, real Postgres) and 3
  Playwright E2E, all passing; ruff, mypy --strict, ESLint, Prettier, tsc clean; api-types
  regenerated. Status → In Review; PR opened: https://github.com/Built-By-Curiosity/clinicflow-bmad-poc/pull/3
