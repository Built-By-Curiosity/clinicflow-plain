import { useEffect, useState } from 'react';
import type { VisitType } from '@clinicflow/api-types';
import { api } from '../api/client';
import { formatTime } from '../time';

/** Free start times for one doctor + day. Only free times are offered, so a receptionist
 * cannot pick a taken slot; the API still rejects double-bookings if two people race. */
export function SlotPicker({
  doctorId,
  date,
  visitType,
  selected,
  onSelect,
  refreshKey = 0,
}: {
  doctorId: number;
  date: string;
  visitType: VisitType;
  selected: string | null;
  onSelect: (startAt: string) => void;
  refreshKey?: number;
}) {
  const key = `${doctorId}|${date}|${visitType}|${refreshKey}`;
  const [result, setResult] = useState<{ key: string; slots?: string[]; error?: string }>();

  useEffect(() => {
    let live = true;
    api
      .slots(doctorId, date, visitType)
      .then((s) => live && setResult({ key, slots: s.slots }))
      .catch((e: Error) => live && setResult({ key, error: e.message }));
    return () => {
      live = false;
    };
  }, [doctorId, date, visitType, key]);

  // A result for other inputs is stale: show "loading" until the new one arrives.
  const current = result?.key === key ? result : undefined;
  const slots = current?.slots ?? null;
  const error = current?.error ?? null;

  if (error) return <p className="error">{error}</p>;
  if (!slots) return <p className="muted">Loading free times…</p>;
  if (slots.length === 0) return <p className="muted">No free times on this day.</p>;
  return (
    <div className="slots" role="group" aria-label="Free times">
      {slots.map((s) => (
        <button
          key={s}
          type="button"
          className={s === selected ? 'slot selected' : 'slot'}
          aria-pressed={s === selected}
          onClick={() => onSelect(s)}
        >
          {formatTime(s)}
        </button>
      ))}
    </div>
  );
}
