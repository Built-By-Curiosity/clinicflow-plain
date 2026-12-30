import { useEffect, useState, type FormEvent } from 'react';
import type { IntakeIn, PatientCreate, PatientOut } from '@clinicflow/api-types';
import { ApiError, api } from '../api/client';

export function Patients({ onBook }: { onBook: (patientId: number) => void }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<PatientOut[]>([]);
  const [selected, setSelected] = useState<PatientOut | null>(null);
  const [registering, setRegistering] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      api
        .searchPatients(query)
        .then(setResults)
        .catch((e: Error) => setError(e.message));
    }, 200);
    return () => clearTimeout(t);
  }, [query]);

  return (
    <section>
      <h2>Patients</h2>
      <div className="toolbar">
        <label>
          Search
          <input
            type="search"
            placeholder="Name or phone"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <button
          type="button"
          onClick={() => {
            setRegistering(true);
            setSelected(null);
          }}
        >
          Register new patient
        </button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="split">
        <ul className="list" aria-label="Patients">
          {results.map((p) => (
            <li key={p.id} className={selected?.id === p.id ? 'selected' : ''}>
              <button
                type="button"
                className="link"
                onClick={() => {
                  setSelected(p);
                  setRegistering(false);
                }}
              >
                {p.last_name}, {p.first_name}
              </button>{' '}
              <span className="muted small">
                {p.date_of_birth} {p.has_intake ? '' : '· no intake'}
              </span>
            </li>
          ))}
          {results.length === 0 && <li className="muted">No patients found.</li>}
        </ul>
        <div>
          {registering && (
            <RegisterForm
              onCreated={(p) => {
                setRegistering(false);
                setSelected(p);
                setResults((r) => [p, ...r]);
              }}
            />
          )}
          {selected && (
            <PatientPanel
              key={selected.id}
              patient={selected}
              onBook={() => onBook(selected.id)}
              onIntakeSaved={() => {
                const updated = { ...selected, has_intake: true };
                setSelected(updated);
                setResults((r) => r.map((x) => (x.id === updated.id ? updated : x)));
              }}
            />
          )}
        </div>
      </div>
    </section>
  );
}

const emptyToNull = (s: string) => (s.trim() === '' ? null : s);

function RegisterForm({ onCreated }: { onCreated: (p: PatientOut) => void }) {
  const [form, setForm] = useState({
    first_name: '',
    last_name: '',
    date_of_birth: '',
    phone: '',
    email: '',
  });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const body: PatientCreate = {
      first_name: form.first_name,
      last_name: form.last_name,
      date_of_birth: form.date_of_birth,
      phone: emptyToNull(form.phone),
      email: emptyToNull(form.email),
    };
    try {
      onCreated(await api.registerPatient(body));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <form className="card" onSubmit={submit} aria-label="Register patient">
      <h3>Register new patient</h3>
      <label>
        First name
        <input required value={form.first_name} onChange={set('first_name')} />
      </label>
      <label>
        Last name
        <input required value={form.last_name} onChange={set('last_name')} />
      </label>
      <label>
        Date of birth
        <input type="date" required value={form.date_of_birth} onChange={set('date_of_birth')} />
      </label>
      <label>
        Phone (for SMS reminders)
        <input type="tel" value={form.phone} onChange={set('phone')} />
      </label>
      <label>
        Email (for email reminders)
        <input type="email" value={form.email} onChange={set('email')} />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit">Register patient</button>
    </form>
  );
}

function PatientPanel({
  patient,
  onBook,
  onIntakeSaved,
}: {
  patient: PatientOut;
  onBook: () => void;
  onIntakeSaved: () => void;
}) {
  const [intake, setIntake] = useState({
    reason_for_visit: '',
    allergies: '',
    medications: '',
    emergency_contact_name: '',
    emergency_contact_phone: '',
  });
  const [loaded, setLoaded] = useState(!patient.has_intake);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!patient.has_intake) return;
    api
      .intake(patient.id)
      .then((i) =>
        setIntake({
          reason_for_visit: i.reason_for_visit,
          allergies: i.allergies ?? '',
          medications: i.medications ?? '',
          emergency_contact_name: i.emergency_contact_name ?? '',
          emergency_contact_phone: i.emergency_contact_phone ?? '',
        }),
      )
      .catch((e: ApiError) => e.status !== 404 && setError(e.message))
      .finally(() => setLoaded(true));
  }, [patient.id, patient.has_intake]);

  const set = (k: keyof typeof intake) => (e: { target: { value: string } }) => {
    setSaved(false);
    setIntake({ ...intake, [k]: e.target.value });
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const body: IntakeIn = {
      reason_for_visit: intake.reason_for_visit,
      allergies: emptyToNull(intake.allergies),
      medications: emptyToNull(intake.medications),
      emergency_contact_name: emptyToNull(intake.emergency_contact_name),
      emergency_contact_phone: emptyToNull(intake.emergency_contact_phone),
    };
    try {
      await api.saveIntake(patient.id, body);
      setSaved(true);
      onIntakeSaved();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="card">
      <h3 data-testid="patient-name">
        {patient.first_name} {patient.last_name}
      </h3>
      <p className="muted">
        Born {patient.date_of_birth} · {patient.phone ?? 'no phone'} · {patient.email ?? 'no email'}
      </p>
      <button type="button" onClick={onBook}>
        Book appointment for this patient
      </button>
      {loaded && (
        <form onSubmit={submit} aria-label="Intake form">
          <h4>Intake form</h4>
          <label>
            Reason for visit (required)
            <textarea required value={intake.reason_for_visit} onChange={set('reason_for_visit')} />
          </label>
          <label>
            Allergies
            <textarea value={intake.allergies} onChange={set('allergies')} />
          </label>
          <label>
            Current medications
            <textarea value={intake.medications} onChange={set('medications')} />
          </label>
          <label>
            Emergency contact name
            <input value={intake.emergency_contact_name} onChange={set('emergency_contact_name')} />
          </label>
          <label>
            Emergency contact phone
            <input
              type="tel"
              value={intake.emergency_contact_phone}
              onChange={set('emergency_contact_phone')}
            />
          </label>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {saved && (
            <p className="notice" role="status">
              Intake saved.
            </p>
          )}
          <button type="submit">Save intake</button>
        </form>
      )}
    </div>
  );
}
