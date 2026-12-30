import type {
  AppointmentCreate,
  AppointmentOut,
  AvailabilityDay,
  AvailabilityOut,
  DoctorOut,
  HealthResponse,
  IntakeIn,
  IntakeOut,
  PatientCreate,
  PatientOut,
  ReminderRunOut,
  SlotsOut,
  TokenResponse,
  UserOut,
  VisitType,
} from '@clinicflow/api-types';

export const API_URL: string = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';

const TOKEN_KEY = 'clinicflow.token';

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Turns FastAPI error bodies ({detail: string | [{msg, loc}]}) into one readable line. */
function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { msg?: string; loc?: unknown[] }) => {
        const field = d.loc?.slice(1).join('.');
        return field ? `${field}: ${d.msg ?? 'invalid'}` : (d.msg ?? 'invalid');
      })
      .join('; ');
  }
  return `Request failed (${status})`;
}

/** Called when the session token is rejected, so the app can return to the login screen. */
let onUnauthorized: () => void = () => {};
export function setOnUnauthorized(fn: () => void): void {
  onUnauthorized = fn;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data: unknown = res.headers.get('content-type')?.includes('json') ? await res.json() : null;
  if (!res.ok) {
    if (res.status === 401 && token) onUnauthorized();
    throw new ApiError(res.status, errorMessage(data, res.status));
  }
  return data as T;
}

const q = (params: Record<string, string | number | undefined>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') s.set(k, String(v));
  return s.toString();
};

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_URL}/health`);
  if (!res.ok) throw new Error(`API health check failed: ${res.status}`);
  return (await res.json()) as HealthResponse;
}

export const api = {
  login: (email: string, password: string) =>
    request<TokenResponse>('POST', '/auth/login', { email, password }),
  me: () => request<UserOut>('GET', '/auth/me'),

  doctors: () => request<DoctorOut[]>('GET', '/doctors'),
  availability: (doctorId: number) =>
    request<AvailabilityOut>('GET', `/doctors/${doctorId}/availability`),
  setAvailability: (doctorId: number, days: AvailabilityDay[]) =>
    request<AvailabilityOut>('PUT', `/doctors/${doctorId}/availability`, { days }),
  slots: (doctorId: number, date: string, visitType: VisitType) =>
    request<SlotsOut>('GET', `/doctors/${doctorId}/slots?${q({ date, visit_type: visitType })}`),

  searchPatients: (query: string) => request<PatientOut[]>('GET', `/patients?${q({ q: query })}`),
  registerPatient: (p: PatientCreate) => request<PatientOut>('POST', '/patients', p),
  intake: (patientId: number) => request<IntakeOut>('GET', `/patients/${patientId}/intake`),
  saveIntake: (patientId: number, intake: IntakeIn) =>
    request<IntakeOut>('PUT', `/patients/${patientId}/intake`, intake),

  day: (date: string, doctorId?: number) =>
    request<AppointmentOut[]>('GET', `/appointments?${q({ date, doctor_id: doctorId })}`),
  book: (a: AppointmentCreate) => request<AppointmentOut>('POST', '/appointments', a),
  reschedule: (id: number, startAt: string) =>
    request<AppointmentOut>('POST', `/appointments/${id}/reschedule`, { start_at: startAt }),
  cancel: (id: number, reason: string) =>
    request<AppointmentOut>('POST', `/appointments/${id}/cancel`, { reason }),

  runReminders: () => request<ReminderRunOut>('POST', '/reminders/run'),
};
