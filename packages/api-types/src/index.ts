// Hand-written convenience aliases over the generated OpenAPI types.
export type { paths, components } from './schema';
import type { components } from './schema';

export type Schemas = components['schemas'];
export type HealthResponse = Schemas['HealthResponse'];

export type Role = Schemas['Role'];
export type VisitType = Schemas['VisitType'];
export type UserOut = Schemas['UserOut'];
export type TokenResponse = Schemas['TokenResponse'];
export type DoctorOut = Schemas['DoctorOut'];
export type AvailabilityDay = Schemas['AvailabilityDay'];
export type AvailabilityOut = Schemas['AvailabilityOut'];
export type SlotsOut = Schemas['SlotsOut'];
export type PatientCreate = Schemas['PatientCreate'];
export type PatientOut = Schemas['PatientOut'];
export type IntakeIn = Schemas['IntakeIn'];
export type IntakeOut = Schemas['IntakeOut'];
export type AppointmentCreate = Schemas['AppointmentCreate'];
export type AppointmentOut = Schemas['AppointmentOut'];
export type ReminderRunOut = Schemas['ReminderRunOut'];
