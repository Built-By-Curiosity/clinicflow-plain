/** All times are shown in the clinic's time zone, whatever the browser's zone is. */
export const CLINIC_TZ = 'America/Chicago';

const timeFmt = new Intl.DateTimeFormat('en-US', {
  timeZone: CLINIC_TZ,
  hour: 'numeric',
  minute: '2-digit',
});

const dayFmt = new Intl.DateTimeFormat('en-CA', {
  timeZone: CLINIC_TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

export function formatTime(iso: string): string {
  return timeFmt.format(new Date(iso));
}

/** YYYY-MM-DD of an instant, in clinic local time. */
export function clinicDate(d: Date = new Date()): string {
  return dayFmt.format(d);
}

export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
