import { useEffect, useState } from 'react';
import type { AppointmentOut, DoctorOut, PatientOut, VisitType } from '@clinicflow/api-types';
import { api } from '../api/client';
import { SlotPicker } from '../components/SlotPicker';
import { clinicDate, formatTime } from '../time';

export function Book({
  initialPatientId,
  onBooked,
}: {
  initialPatientId: number | null;
  onBooked: () => void;
}) {
  const [query, setQuery] = useState('');
  const [patients, setPatients] = useState<PatientOut[]>([]);
  const [patientId, setPatientId] = useState<number | null>(initialPatientId);
  const [doctors, setDoctors] = useState<DoctorOut[]>([]);
  const [doctorId, setDoctorId] = useState<number | null>(null);
  const [visitType, setVisitType] = useState<VisitType>('STANDARD');
  const [date, setDate] = useState(clinicDate());
  const [slot, setSlot] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<AppointmentOut | null>(null);
  const [refresh, setRefresh] = useState(0);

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
    const t = setTimeout(() => {
      api
        .searchPatients(query)
        .then(setPatients)
        .catch((e: Error) => setError(e.message));
    }, 200);
    return () => clearTimeout(t);
  }, [query]);

  const book = async () => {
    if (patientId === null || doctorId === null || slot === null) return;
    setError(null);
    try {
      const appt = await api.book({
        patient_id: patientId,
        doctor_id: doctorId,
        visit_type: visitType,
        start_at: slot,
      });
      setDone(appt);
      setSlot(null);
      onBooked();
    } catch (e) {
      setError((e as Error).message);
      setSlot(null);
    } finally {
      setRefresh((n) => n + 1); // re-fetch free times either way
    }
  };

  const selectedPatient = patients.find((p) => p.id === patientId);

  return (
    <section>
      <h2>Book appointment</h2>
      {done && (
        <p className="notice" role="status">
          Booked {done.patient_name} with {done.doctor_name} on{' '}
          {clinicDate(new Date(done.start_at))} at {formatTime(done.start_at)}.
        </p>
      )}
      <div className="card">
        <h3>1. Patient</h3>
        <label>
          Find patient
          <input
            type="search"
            placeholder="Name or phone"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <label>
          Patient
          <select
            value={patientId ?? ''}
            onChange={(e) => setPatientId(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">Choose a patient…</option>
            {patientId !== null && !selectedPatient && (
              <option value={patientId}>Patient #{patientId}</option>
            )}
            {patients.map((p) => (
              <option key={p.id} value={p.id}>
                {p.last_name}, {p.first_name} ({p.date_of_birth})
              </option>
            ))}
          </select>
        </label>

        <h3>2. Doctor, visit type and day</h3>
        <div className="toolbar">
          <label>
            Doctor
            <select
              value={doctorId ?? ''}
              onChange={(e) => {
                setDoctorId(Number(e.target.value));
                setSlot(null);
              }}
            >
              {doctors.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.full_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Visit type
            <select
              value={visitType}
              onChange={(e) => {
                setVisitType(e.target.value as VisitType);
                setSlot(null);
              }}
            >
              <option value="STANDARD">Standard (15 min)</option>
              <option value="NEW_PATIENT">New patient (30 min)</option>
            </select>
          </label>
          <label>
            Day
            <input
              type="date"
              value={date}
              min={clinicDate()}
              onChange={(e) => {
                setDate(e.target.value);
                setSlot(null);
              }}
            />
          </label>
        </div>

        <h3>3. Time</h3>
        {doctorId !== null && date && (
          <SlotPicker
            doctorId={doctorId}
            date={date}
            visitType={visitType}
            selected={slot}
            onSelect={setSlot}
            refreshKey={refresh}
          />
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button type="button" disabled={patientId === null || slot === null} onClick={book}>
          Book {slot ? `at ${formatTime(slot)}` : ''}
        </button>
      </div>
    </section>
  );
}
