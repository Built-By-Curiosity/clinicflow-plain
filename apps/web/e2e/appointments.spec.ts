import { expect, test, type Page } from '@playwright/test';

// Synthetic accounts created by `python -m clinicflow_api.seed` (see e2e/global-setup.ts).
const PASSWORD = process.env.SEED_PASSWORD ?? 'clinicflow-demo';
const RECEPTIONIST = 'front1@maplegrove.test';
const DOCTOR = 'lucia.moreno@maplegrove.test';
const DOCTOR_NAME = 'Dr. Lucia Moreno';

/** A random weekday 1-12 months ahead, so repeated local runs don't fill up one day. */
function futureWeekday(): string {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() + 30 + Math.floor(Math.random() * 330));
  while (d.getUTCDay() === 0 || d.getUTCDay() === 6) d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

async function login(page: Page, email: string) {
  await page.goto('/');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByTestId('current-user')).toBeVisible();
}

test('login rejects a wrong password', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Email').fill(RECEPTIONIST);
  await page.getByLabel('Password').fill('wrong-password');
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('alert')).toHaveText('Incorrect email or password');
});

test('receptionist registers a patient, books, reschedules and cancels; doctor sees own day', async ({
  page,
}) => {
  const lastName = `E2e${Date.now()}`;
  const fullName = `Testy ${lastName}`;
  const day = futureWeekday();

  await login(page, RECEPTIONIST);

  // Register + intake
  await page.getByRole('button', { name: 'Patients' }).click();
  await page.getByRole('button', { name: 'Register new patient' }).click();
  const reg = page.getByRole('form', { name: 'Register patient' });
  await reg.getByLabel('First name').fill('Testy');
  await reg.getByLabel('Last name').fill(lastName);
  await reg.getByLabel('Date of birth').fill('1991-04-12');
  await reg.getByLabel('Phone (for SMS reminders)').fill('+1 312 555 0150');
  await reg.getByLabel('Email (for email reminders)').fill('testy@example.test');
  await reg.getByRole('button', { name: 'Register patient' }).click();
  await expect(page.getByTestId('patient-name')).toHaveText(fullName);

  const intake = page.getByRole('form', { name: 'Intake form' });
  await intake.getByLabel('Reason for visit (required)').fill('Seasonal allergies');
  await intake.getByLabel('Allergies', { exact: true }).fill('None known');
  await intake.getByRole('button', { name: 'Save intake' }).click();
  await expect(page.getByText('Intake saved.')).toBeVisible();

  // Book
  await page.getByRole('button', { name: 'Book appointment for this patient' }).click();
  await page.getByLabel('Find patient').fill(lastName);
  await page
    .getByRole('combobox', { name: 'Patient', exact: true })
    .selectOption({ label: `${lastName}, Testy (1991-04-12)` });
  await page.getByRole('combobox', { name: 'Doctor' }).selectOption({ label: DOCTOR_NAME });
  await page.getByRole('combobox', { name: 'Visit type' }).selectOption('NEW_PATIENT');
  await page.getByLabel('Day').fill(day);
  const slots = page.getByRole('group', { name: 'Free times' });
  const first = slots.getByRole('button').first();
  const bookedTime = (await first.textContent()) ?? '';
  await first.click();
  await page.getByRole('button', { name: `Book at ${bookedTime}` }).click();
  await expect(page.getByRole('status')).toContainText(`Booked ${fullName} with ${DOCTOR_NAME}`);
  // The booked time is no longer offered: no double-booking from the UI.
  await expect(slots.getByRole('button', { name: bookedTime, exact: true })).toHaveCount(0);

  // Dashboard
  await page.getByRole('button', { name: 'Daily schedule' }).click();
  await page.getByLabel('Date').fill(day);
  await page.getByRole('combobox', { name: 'Doctor' }).selectOption({ label: DOCTOR_NAME });
  const row = page.getByTestId('appointment-row').filter({ hasText: fullName });
  await expect(row).toContainText(bookedTime);
  await expect(row).toContainText('New patient (30 min)');
  await expect(row).toContainText('Booked');

  // Reschedule to another free time
  await row.getByRole('button', { name: 'Reschedule' }).click();
  const newSlot = page.getByRole('group', { name: 'Free times' }).getByRole('button').nth(1);
  const newTime = (await newSlot.textContent()) ?? '';
  await newSlot.click();
  await page.getByRole('button', { name: 'Confirm new time' }).click();
  await expect(row).toContainText(newTime);

  // Cancel (reason required)
  await row.getByRole('button', { name: 'Cancel' }).click();
  await page.getByLabel('Cancellation reason').fill('Patient travelling');
  await page.getByRole('button', { name: 'Confirm cancellation' }).click();
  await expect(row).toContainText('Cancelled');
  await expect(row).toContainText('Patient travelling');
  await expect(row.getByRole('button', { name: 'Cancel' })).toHaveCount(0);

  // The doctor sees their own day, read-only.
  await page.getByRole('button', { name: 'Log out' }).click();
  await login(page, DOCTOR);
  await expect(page.getByRole('heading', { name: 'My day' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Book appointment' })).toHaveCount(0);
  await page.getByLabel('Date').fill(day);
  const docRow = page.getByTestId('appointment-row').filter({ hasText: fullName });
  await expect(docRow).toContainText('Cancelled');
  await expect(docRow.getByRole('button')).toHaveCount(0);
});
