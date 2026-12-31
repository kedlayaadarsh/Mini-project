import { api } from '../../services/api';

export type Reminder = {
  id: string; prescription_medicine_id: string; medicine_name: string; title: string;
  frequency: 'daily' | 'weekly'; times: string[]; days_of_week: number[]; timezone: string;
  starts_on: string; ends_on: string | null; next_trigger_at: string | null; notes: string | null;
  status: 'active' | 'paused' | 'completed' | 'cancelled'; created_at: string; updated_at: string;
};
export type ConfirmedMedicineOption = { prescription_medicine_id: string; prescription_id: string; medicine_name: string; strength: string | null; dosage: string | null; frequency: string | null; duration: string | null };
export type ReminderLog = { id: string; scheduled_for: string; medication_action: string; medication_action_at: string | null; notification_delivery_status: string; notes: string | null };
export type Appointment = { id: string; facility_name: string; doctor_name: string | null; appointment_date: string; appointment_time: string; address: string | null; visit_purpose: string | null; notes: string | null; status: string; reminder_enabled: boolean; created_at: string; updated_at: string };
export type HealthcareDocument = { id: string; patient_profile_id: string; appointment_id: string | null; document_type: string; title: string | null; facility_name: string | null; visit_date: string | null; original_filename: string; media_type: string; byte_size: number; processing_status: string; verification_status: string; created_at: string; updated_at: string };
export type HealthRecord = { id: string; record_type: string; title: string; occurred_at: string; summary: string | null; href: string | null };
export type Profile = { id: string; email: string; display_name: string | null; is_active: boolean; created_at: string; patient_profile: { id: string; display_name: string; date_of_birth: string | null; relationship_label: string | null } };
export type NearbyFacility = { place_id: string; name: string; category: string; address: string | null; latitude: number | null; longitude: number | null; distance_meters: number | null; rating: number | null; phone: string | null; maps_uri: string | null };
export type ResolvedLocation = { formatted_address: string; latitude: number; longitude: number };
export type DashboardSummary = { prescription_count: number; active_reminder_count: number; upcoming_appointment_count: number; document_count: number; today_reminders: Reminder[]; upcoming_appointments: Appointment[]; recent_prescriptions: Array<{ id: string; prescriber_name: string | null; issued_on: string | null; created_at: string; documents: Array<{ id: string; original_filename: string; document_type: string; created_at: string }> }>; recent_documents: HealthcareDocument[] };

export const workspaceService = {
  async reminders() { return (await api.get<Reminder[]>('/reminders')).data; },
  async todayReminders() { return (await api.get<Reminder[]>('/reminders/today')).data; },
  async eligibleMedicines() { return (await api.get<ConfirmedMedicineOption[]>('/reminders/eligible-medicines')).data; },
  async createReminder(payload: Record<string, unknown>) { return (await api.post<Reminder>('/reminders', payload)).data; },
  async updateReminder(id: string, payload: Record<string, unknown>) { return (await api.patch<Reminder>(`/reminders/${id}`, payload)).data; },
  async pauseReminder(id: string) { return (await api.patch<Reminder>(`/reminders/${id}/pause`)).data; },
  async resumeReminder(id: string) { return (await api.patch<Reminder>(`/reminders/${id}/resume`)).data; },
  async markReminder(id: string, action: 'taken' | 'skipped', scheduled_for?: string) { return (await api.post<Reminder>(`/reminders/${id}/mark-${action}`, { scheduled_for })).data; },
  async reminderHistory(id: string) { return (await api.get<ReminderLog[]>(`/reminders/${id}/history`)).data; },
  async deleteReminder(id: string) { await api.delete(`/reminders/${id}`); },
  async appointments(period: 'all' | 'upcoming' | 'past' = 'all', filters: { q?: string; status?: string; date_from?: string; date_to?: string } = {}) { return (await api.get<Appointment[]>(period === 'all' ? '/appointments' : `/appointments/${period}`, { params: filters })).data; },
  async createAppointment(payload: Record<string, unknown>) { return (await api.post<Appointment>('/appointments', payload)).data; },
  async updateAppointment(id: string, payload: Record<string, unknown>) { return (await api.patch<Appointment>(`/appointments/${id}`, payload)).data; },
  async cancelAppointment(id: string) { return (await api.patch<Appointment>(`/appointments/${id}/cancel`)).data; },
  async deleteAppointment(id: string) { await api.delete(`/appointments/${id}`); },
  async documents(params: Record<string, string | number | undefined> = {}) { return (await api.get<HealthcareDocument[]>('/documents', { params })).data; },
  async uploadDocument(file: File, fields: { patient_profile_id: string; document_type: string; title?: string; facility_name?: string; visit_date?: string; appointment_id?: string }) {
    const form = new FormData(); form.append('file', file); Object.entries(fields).forEach(([key, value]) => { if (value) form.append(key, value); });
    return (await api.post<HealthcareDocument>('/documents', form)).data;
  },
  async updateDocument(id: string, payload: Record<string, unknown>) { return (await api.patch<HealthcareDocument>(`/documents/${id}`, payload)).data; },
  async deleteDocument(id: string) { await api.delete(`/documents/${id}`); },
  async documentBlob(id: string, preview = false) { return (await api.get<Blob>(`/documents/${id}/${preview ? 'preview' : 'download'}`, { responseType: 'blob' })).data; },
  async healthRecords(params: Record<string, string | number | undefined> = {}) { return (await api.get<HealthRecord[]>('/health-records', { params })).data; },
  async profile() { return (await api.get<Profile>('/profile')).data; },
  async updateProfile(payload: Record<string, unknown>) { return (await api.patch<Profile>('/profile', payload)).data; },
  async dashboard() { return (await api.get<DashboardSummary>('/dashboard')).data; },
  async nearby(q: string, category: string, coordinates?: { latitude: number; longitude: number }) {
    return (await api.get<NearbyFacility[]>('/nearby-healthcare', { params: { q, category, ...coordinates } })).data;
  },
  async resolveNearbyLocation(query: string) {
    return (await api.get<ResolvedLocation>('/nearby-healthcare/resolve-location', { params: { query } })).data;
  },
};
