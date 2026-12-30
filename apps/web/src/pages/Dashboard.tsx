import { useCallback, useEffect, useState } from 'react';
import type { AppointmentOut, DoctorOut, UserOut } from '@clinicflow/api-types';
import { api } from '../api/client';
import { SlotPicker } from '../components/SlotPicker';
import { addDays, clinicDate, formatTime } from '../time';

const VISIT_LABEL = { STANDARD: 'Standard (15 min)', NEW_PATIENT: 'New patient (30 min)' };

export function Dashboard({ user }: { user: UserOut }) {
  const frontDesk = user.role !== 'DOCTOR';
  const [date, setDate] = useState(clinicDate());
  const [doctorId, setDoctorId] = useState<number | undefined>(undefined);
  const [doctors, setDoctors] = useState<DoctorOut[]>([]);
  const [rows, setRows] = useState<AppointmentOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (frontDesk)
      api
        .doctors()
        .then(setDoctors)
        .catch(() => setDoctors([]));
  }, [frontDesk]);

  const [reloadKey, setReloadKey] = useState(0);
  const load = useCallback(() => setReloadKey((n) => n + 1), []);

  useEffect(() => {
    let live = true;
    api
      .day(date, frontDesk ? doctorId : undefined)
      .then((r) => {
        if (!live) return;
        setRows(r);
        setError(null);
      })
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [date, doctorId, frontDesk, reloadKey]);

  const sendReminders = async () => {
    try {
      const r = await api.runReminders();
      setNotice(`Reminders sent: ${r.sent} message(s) for ${r.appointments} appointment(s).`);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const booked = rows?.filter((r) => r.status === 'BOOKED').length ?? 0;

  return (
    <section>
      <h2>{frontDesk ? 'Daily schedule' : 'My day'}</h2>
      <div className="toolbar">
        <button type="button" onClick={() => setDate(addDays(date, -1))} aria-label="Previous day">
          ‹
        </button>
        <label>
          Date
          <input
            type="date"
            value={date}
            onChange={(e) => e.target.value && setDate(e.target.value)}
          />
        </label>
        <button type="button" onClick={() => setDate(addDays(date, 1))} aria-label="Next day">
          ›
        </button>
        <button type="button" onClick={() => setDate(clinicDate())}>
          Today
        </button>
        {frontDesk && (
          <label>
            Doctor
            <select
              value={doctorId ?? ''}
              onChange={(e) => setDoctorId(e.target.value ? Number(e.target.value) : undefined)}
            >
              <option value="">All doctors</option>
              {doctors.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.full_name}
                </option>
              ))}
            </select>
          </label>
        )}
        {frontDesk && (
          <button type="button" onClick={sendReminders}>
            Send due reminders
          </button>
        )}
      </div>
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {rows && (
        <p className="muted" data-testid="day-summary">
          {booked} booked, {rows.length - booked} cancelled
        </p>
      )}
      {rows && rows.length === 0 && <p>No appointments on this day.</p>}
      {rows && rows.length > 0 && (
        <table className="schedule">
          <thead>
            <tr>
              <th>Time</th>
              <th>Patient</th>
              {frontDesk && <th>Doctor</th>}
              <th>Visit</th>
              <th>Status</th>
              <th>Reminder</th>
              {frontDesk && <th>Actions</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((a) => (
              <Row key={a.id} appt={a} frontDesk={frontDesk} onChanged={load} />
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Row({
  appt,
  frontDesk,
  onChanged,
}: {
  appt: AppointmentOut;
  frontDesk: boolean;
  onChanged: () => void;
}) {
  const [mode, setMode] = useState<'none' | 'cancel' | 'reschedule'>('none');
  const [reason, setReason] = useState('');
  const [newDate, setNewDate] = useState(clinicDate(new Date(appt.start_at)));
  const [slot, setSlot] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const active = appt.status === 'BOOKED' && new Date(appt.start_at) > new Date();
  const cols = frontDesk ? 7 : 5;

  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
      setMode('none');
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <tr className={appt.status === 'CANCELLED' ? 'cancelled' : ''} data-testid="appointment-row">
        <td>
          {formatTime(appt.start_at)}–{formatTime(appt.end_at)}
        </td>
        <td>{appt.patient_name}</td>
        {frontDesk && <td>{appt.doctor_name}</td>}
        <td>{VISIT_LABEL[appt.visit_type]}</td>
        <td>
          {appt.status === 'BOOKED' ? 'Booked' : 'Cancelled'}
          {appt.late_cancellation && <span className="badge warn">late</span>}
          {appt.cancel_reason && <div className="muted small">{appt.cancel_reason}</div>}
        </td>
        <td>{appt.reminder_sent ? 'Sent' : '—'}</td>
        {frontDesk && (
          <td>
            {active && (
              <>
                <button type="button" className="small" onClick={() => setMode('reschedule')}>
                  Reschedule
                </button>{' '}
                <button type="button" className="small danger" onClick={() => setMode('cancel')}>
                  Cancel
                </button>
              </>
            )}
          </td>
        )}
      </tr>
      {mode !== 'none' && (
        <tr className="action-row">
          <td colSpan={cols}>
            {mode === 'cancel' && (
              <form
                className="inline"
                onSubmit={(e) => {
                  e.preventDefault();
                  void run(() => api.cancel(appt.id, reason));
                }}
              >
                <label>
                  Cancellation reason
                  <input required value={reason} onChange={(e) => setReason(e.target.value)} />
                </label>
                <button type="submit" className="danger">
                  Confirm cancellation
                </button>
                <button type="button" className="link" onClick={() => setMode('none')}>
                  Keep appointment
                </button>
              </form>
            )}
            {mode === 'reschedule' && (
              <div>
                <label>
                  New date
                  <input
                    type="date"
                    value={newDate}
                    onChange={(e) => {
                      setNewDate(e.target.value);
                      setSlot(null);
                    }}
                  />
                </label>
                {newDate && (
                  <SlotPicker
                    doctorId={appt.doctor_id}
                    date={newDate}
                    visitType={appt.visit_type}
                    selected={slot}
                    onSelect={setSlot}
                  />
                )}
                <button
                  type="button"
                  disabled={!slot}
                  onClick={() => slot && void run(() => api.reschedule(appt.id, slot))}
                >
                  Confirm new time
                </button>
                <button type="button" className="link" onClick={() => setMode('none')}>
                  Close
                </button>
              </div>
            )}
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
          </td>
        </tr>
      )}
    </>
  );
}
