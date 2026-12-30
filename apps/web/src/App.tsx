import { useEffect, useState } from 'react';
import type { UserOut } from '@clinicflow/api-types';
import { api, getHealth, getToken, setOnUnauthorized, setToken } from './api/client';
import { Login } from './pages/Login';
import { Dashboard } from './pages/Dashboard';
import { Patients } from './pages/Patients';
import { Book } from './pages/Book';
import { Availability } from './pages/Availability';
import './styles.css';

type ApiState = 'checking' | 'ok' | 'unreachable';
type Page = 'dashboard' | 'patients' | 'book' | 'availability';

const PAGES: { id: Page; label: string; roles: UserOut['role'][] }[] = [
  { id: 'dashboard', label: 'Daily schedule', roles: ['ADMIN', 'DOCTOR', 'RECEPTIONIST'] },
  { id: 'patients', label: 'Patients', roles: ['ADMIN', 'RECEPTIONIST'] },
  { id: 'book', label: 'Book appointment', roles: ['ADMIN', 'RECEPTIONIST'] },
  { id: 'availability', label: 'Availability', roles: ['ADMIN', 'DOCTOR', 'RECEPTIONIST'] },
];

export function App() {
  const [apiState, setApiState] = useState<ApiState>('checking');
  const [user, setUser] = useState<UserOut | null>(null);
  const [restoring, setRestoring] = useState(() => getToken() !== null);
  const [page, setPage] = useState<Page>('dashboard');
  const [bookFor, setBookFor] = useState<number | null>(null);

  useEffect(() => {
    getHealth()
      .then((h) => setApiState(h.status === 'ok' ? 'ok' : 'unreachable'))
      .catch(() => setApiState('unreachable'));
  }, []);

  useEffect(() => {
    setOnUnauthorized(() => {
      setToken(null);
      setUser(null);
    });
    if (!getToken()) return;
    api
      .me()
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setRestoring(false));
  }, []);

  const logout = () => {
    setToken(null);
    setUser(null);
    setPage('dashboard');
  };

  const status = (
    <p className="muted">
      API status: <strong data-testid="api-status">{apiState}</strong>
    </p>
  );

  if (!user) {
    return (
      <main className="container narrow">
        <h1>ClinicFlow</h1>
        {status}
        {!restoring && (
          <Login
            onLogin={(token, u) => {
              setToken(token);
              setUser(u);
            }}
          />
        )}
      </main>
    );
  }

  const pages = PAGES.filter((p) => p.roles.includes(user.role));

  return (
    <div>
      <header className="topbar">
        <h1>ClinicFlow</h1>
        <nav aria-label="Main">
          {pages.map((p) => (
            <button
              key={p.id}
              className={page === p.id ? 'tab active' : 'tab'}
              aria-current={page === p.id ? 'page' : undefined}
              onClick={() => setPage(p.id)}
            >
              {p.label}
            </button>
          ))}
        </nav>
        <span className="who">
          <span data-testid="current-user">{user.full_name}</span> ({user.role.toLowerCase()})
          <button className="link" onClick={logout}>
            Log out
          </button>
        </span>
      </header>
      <main className="container">
        {page === 'dashboard' && <Dashboard user={user} />}
        {page === 'patients' && (
          <Patients
            onBook={(patientId) => {
              setBookFor(patientId);
              setPage('book');
            }}
          />
        )}
        {page === 'book' && <Book initialPatientId={bookFor} onBooked={() => setBookFor(null)} />}
        {page === 'availability' && <Availability user={user} />}
        {status}
      </main>
    </div>
  );
}
