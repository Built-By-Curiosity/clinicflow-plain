import { useEffect, useState } from 'react';
import type { AvailabilityDay, DoctorOut, UserOut } from '@clinicflow/api-types';
import { api } from '../api/client';
import { WEEKDAYS } from '../time';

type Row = { works: boolean; start: string; end: string };

const blankWeek = (): Row[] => WEEKDAYS.map(() => ({ works: false, start: '08:00', end: '17:00' }));

export function Availability({ user }: { user: UserOut }) {
  const isDoctor = user.role === 'DOCTOR';
  const [doctors, setDoctors] = useState<DoctorOut[]>([]);
  const [doctorId, setDoctorId] = useState<number | null>(isDoctor ? user.id : null);
  const [week, setWeek] = useState<Row[]>(blankWeek);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  // ADMIN edits anyone's hours; a DOCTOR only their own; RECEPTIONIST reads only.
  const canEdit = user.role === 'ADMIN' || (isDoctor && doctorId === user.id);

  useEffect(() => {
    api
      .doctors()
      .then((d) => {
        setDoctors(d);
        setDoctorId((cur) => cur ?? d[0]?.id ?? null);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (doctorId === null) return;
    api
      .availability(doctorId)
      .then((a) => {
        const w = blankWeek();
        for (const d of a.days) {
          w[d.weekday - 1] = {
            works: true,
            start: d.start_time.slice(0, 5),
            end: d.end_time.slice(0, 5),
          };
        }
        setWeek(w);
      })
      .catch((e: Error) => setError(e.message));
  }, [doctorId]);

  const update = (i: number, patch: Partial<Row>) => {
    setSaved(false);
    setWeek(week.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  };

  const save = async () => {
    if (doctorId === null) return;
    setError(null);
    const days: AvailabilityDay[] = week.flatMap((r, i) =>
      r.works ? [{ weekday: i + 1, start_time: `${r.start}:00`, end_time: `${r.end}:00` }] : [],
    );
    try {
      await api.setAvailability(doctorId, days);
      setSaved(true);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <section>
      <h2>Doctor availability</h2>
      <p className="muted">
        Weekly working hours in clinic time. Clinic hours: Mon–Fri 08:00–17:00, Sat 09:00–13:00,
        closed Sun.
      </p>
      <label>
        Doctor
        <select
          value={doctorId ?? ''}
          onChange={(e) => {
            setSaved(false);
            setDoctorId(Number(e.target.value));
          }}
        >
          {doctors.map((d) => (
            <option key={d.id} value={d.id}>
              {d.full_name}
            </option>
          ))}
        </select>
      </label>
      <table className="week">
        <tbody>
          {week.map((r, i) => (
            <tr key={WEEKDAYS[i]}>
              <th>{WEEKDAYS[i]}</th>
              <td>
                <label className="inline">
                  <input
                    type="checkbox"
                    checked={r.works}
                    disabled={!canEdit}
                    onChange={(e) => update(i, { works: e.target.checked })}
                  />
                  Working
                </label>
              </td>
              <td>
                <input
                  type="time"
                  step={900}
                  aria-label={`${WEEKDAYS[i]} start`}
                  value={r.start}
                  disabled={!canEdit || !r.works}
                  onChange={(e) => update(i, { start: e.target.value })}
                />
                {' – '}
                <input
                  type="time"
                  step={900}
                  aria-label={`${WEEKDAYS[i]} end`}
                  value={r.end}
                  disabled={!canEdit || !r.works}
                  onChange={(e) => update(i, { end: e.target.value })}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {saved && (
        <p className="notice" role="status">
          Availability saved.
        </p>
      )}
      {canEdit ? (
        <button type="button" onClick={save}>
          Save availability
        </button>
      ) : (
        <p className="muted">You can view these hours but not change them.</p>
      )}
    </section>
  );
}
