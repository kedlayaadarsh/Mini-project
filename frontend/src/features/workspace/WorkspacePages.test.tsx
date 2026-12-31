import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

const mocks = vi.hoisted(() => ({
  reminders: vi.fn(), todayReminders: vi.fn(), eligibleMedicines: vi.fn(), createReminder: vi.fn(), updateReminder: vi.fn(), pauseReminder: vi.fn(), resumeReminder: vi.fn(), markReminder: vi.fn(), reminderHistory: vi.fn(), deleteReminder: vi.fn(),
  appointments: vi.fn(), createAppointment: vi.fn(), updateAppointment: vi.fn(), cancelAppointment: vi.fn(), deleteAppointment: vi.fn(),
  documents: vi.fn(), uploadDocument: vi.fn(), updateDocument: vi.fn(), deleteDocument: vi.fn(), documentBlob: vi.fn(),
  healthRecords: vi.fn(), profile: vi.fn(), updateProfile: vi.fn(), nearby: vi.fn(), resolveNearbyLocation: vi.fn(), updateUser: vi.fn(), patients: vi.fn(),
}));

vi.mock('./workspaceService', () => ({ workspaceService: Object.fromEntries(Object.entries(mocks).filter(([key]) => key !== 'updateUser' && key !== 'patients')) }));
vi.mock('../prescriptions/patientService', () => ({ patientService: { list: mocks.patients } }));
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ updateUser: mocks.updateUser, user: { display_name: 'Taylor' } }) }));
vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => <div data-testid="map">{children}</div>,
  TileLayer: () => null,
  CircleMarker: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Popup: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
}));

import { AppointmentsPage } from './AppointmentsPage';
import { DocumentsPage } from './DocumentsPage';
import { HealthRecordsPage } from './HealthRecordsPage';
import { NearbyHealthcarePage } from './NearbyHealthcarePage';
import { ProfilePage } from './ProfilePage';
import { RemindersPage } from './RemindersPage';

const medicine = { prescription_medicine_id: 'med-1', prescription_id: 'rx-1', medicine_name: 'Verified medicine', strength: '10 mg', dosage: null, frequency: null, duration: null };
const profile = { id: 'profile-1', display_name: 'Taylor', date_of_birth: null, relationship_label: 'self', created_at: '', updated_at: '' };
const futureDate = new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);
const appointment = { id: 'appt-1', facility_name: 'Clinic', doctor_name: null, appointment_date: futureDate, appointment_time: '10:00:00', address: null, visit_purpose: null, notes: null, status: 'scheduled', reminder_enabled: false, created_at: new Date().toISOString(), updated_at: new Date().toISOString() };
const reminder = { id: 'reminder-1', prescription_medicine_id: medicine.prescription_medicine_id, medicine_name: medicine.medicine_name, title: 'Morning medicine', frequency: 'daily', times: ['08:00'], days_of_week: [], timezone: 'UTC', starts_on: futureDate, ends_on: null, next_trigger_at: new Date(Date.now() - 60_000).toISOString(), notes: null, status: 'active', created_at: new Date().toISOString(), updated_at: new Date().toISOString() };
const documentItem = { id: 'doc-1', patient_profile_id: 'profile-1', appointment_id: null, document_type: 'lab_report', title: 'Lab result', facility_name: 'Clinic', visit_date: futureDate, original_filename: 'report.png', media_type: 'image/png', byte_size: 10, processing_status: 'uploaded', verification_status: 'pending', created_at: new Date().toISOString(), updated_at: new Date().toISOString() };

function renderPage(page: React.ReactNode) { return render(<MemoryRouter>{page}</MemoryRouter>); }

describe('healthcare workspace pages', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((mock) => mock.mockReset());
    Object.defineProperty(window, 'scrollTo', { configurable: true, value: vi.fn() });
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:workspace-test') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    mocks.reminders.mockResolvedValue([]); mocks.todayReminders.mockResolvedValue([]); mocks.eligibleMedicines.mockResolvedValue([medicine]);
    mocks.appointments.mockResolvedValue([]); mocks.documents.mockResolvedValue([]); mocks.patients.mockResolvedValue([profile]);
    mocks.healthRecords.mockResolvedValue([]); mocks.nearby.mockResolvedValue([]);
    mocks.resolveNearbyLocation.mockResolvedValue({ formatted_address: 'Boston, MA, USA', latitude: 42.36, longitude: -71.06 });
  });
  afterEach(() => cleanup());

  it('creates a reminder from an explicitly confirmed medicine and shows empty history state', async () => {
    mocks.createReminder.mockResolvedValue({});
    renderPage(<RemindersPage />);
    fireEvent.change(await screen.findByLabelText('Confirmed medicine'), { target: { value: medicine.prescription_medicine_id } });
    fireEvent.change(screen.getByLabelText('Time(s), comma separated'), { target: { value: '09:00' } });
    fireEvent.click(screen.getByRole('button', { name: 'Review schedule' }));
    expect(await screen.findByRole('dialog', { name: 'Review reminder schedule' })).toBeTruthy();
    expect(mocks.createReminder).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm and save' }));
    expect(await screen.findByText('Reminder saved.')).toBeTruthy();
    expect(mocks.createReminder).toHaveBeenCalledWith(expect.objectContaining({ prescription_medicine_id: 'med-1', times: ['09:00'] }));
  });

  it('records medication actions and opens reminder history', async () => {
    mocks.reminders.mockResolvedValue([reminder]); mocks.todayReminders.mockResolvedValue([reminder]); mocks.reminderHistory.mockResolvedValue([]);
    renderPage(<RemindersPage />);
    fireEvent.click((await screen.findAllByRole('button', { name: /Taken/ }))[0]);
    expect(mocks.markReminder).toHaveBeenCalledWith('reminder-1', 'taken', reminder.next_trigger_at);
    fireEvent.click((await screen.findAllByRole('button', { name: 'History' }))[0]);
    expect(await screen.findByText(/No actions recorded/)).toBeTruthy();
  });

  it('creates, filters, edits, cancels and deletes appointments through the workspace service', async () => {
    mocks.createAppointment.mockResolvedValue(appointment);
    mocks.appointments.mockResolvedValueOnce([]).mockResolvedValue([appointment]);
    renderPage(<AppointmentsPage />);
    fireEvent.change(await screen.findByLabelText('Hospital or clinic'), { target: { value: 'Clinic' } });
    fireEvent.change(screen.getByLabelText('Date', { selector: 'input' }), { target: { value: futureDate } });
    fireEvent.change(screen.getByLabelText('Time', { selector: 'input' }), { target: { value: '10:00' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create appointment' }));
    expect(await screen.findByText('Appointment created.')).toBeTruthy();
    expect(mocks.createAppointment).toHaveBeenCalledWith(expect.objectContaining({ facility_name: 'Clinic', appointment_time: '10:00' }));
    fireEvent.click((await screen.findAllByRole('button', { name: /Edit/ }))[0]);
    fireEvent.change(screen.getByLabelText('Hospital or clinic'), { target: { value: 'Updated Clinic' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(await screen.findByText('Appointment updated.')).toBeTruthy();
    expect(mocks.updateAppointment).toHaveBeenCalledWith('appt-1', expect.objectContaining({ facility_name: 'Updated Clinic' }));
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    fireEvent.click((await screen.findAllByRole('button', { name: 'Cancel' }))[0]);
    expect(mocks.cancelAppointment).toHaveBeenCalledWith('appt-1');
    fireEvent.click((await screen.findAllByRole('button', { name: /Delete/ }))[0]);
    expect(mocks.deleteAppointment).toHaveBeenCalledWith('appt-1');
  });

  it('uploads, previews, edits and deletes an owned medical document', async () => {
    mocks.uploadDocument.mockResolvedValue(documentItem);
    mocks.documents.mockResolvedValueOnce([]).mockResolvedValue([documentItem]);
    mocks.documentBlob.mockResolvedValue(new Blob(['file']));
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderPage(<DocumentsPage />);
    fireEvent.change(await screen.findByLabelText(/File \(PDF/), { target: { files: [new File(['contents'], 'report.png', { type: 'image/png' })] } });
    fireEvent.submit(screen.getByRole('button', { name: 'Upload securely' }).closest('form')!);
    expect(await screen.findByText('Document uploaded to your private medical records.')).toBeTruthy();
    expect(mocks.uploadDocument).toHaveBeenCalledWith(expect.any(File), expect.objectContaining({ patient_profile_id: 'profile-1', document_type: 'lab_report' }));
    fireEvent.click(screen.getByRole('button', { name: 'Preview report.png' }));
    expect(await screen.findByTitle('Healthcare document preview')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Close preview' }));
    fireEvent.click(screen.getByRole('button', { name: 'Edit report.png' }));
    fireEvent.change(screen.getByLabelText('Document title'), { target: { value: 'Updated lab result' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Document details updated.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Delete report.png' }));
    expect(mocks.deleteDocument).toHaveBeenCalledWith('doc-1');
  });

  it('renders timeline records and requests filtered real data', async () => {
    mocks.healthRecords.mockResolvedValue([{ id: 'record-1', record_type: 'appointment', title: 'Clinic', occurred_at: new Date().toISOString(), summary: null, href: '/appointments/appt-1' }]);
    renderPage(<HealthRecordsPage />);
    expect((await screen.findAllByText('Clinic')).length).toBeGreaterThan(0);
    expect(screen.getByRole('link', { name: 'Open record' }).getAttribute('href')).toBe('/appointments/appt-1');
    fireEvent.change(screen.getByLabelText('Record category'), { target: { value: 'appointment' } });
    expect(mocks.healthRecords).toHaveBeenCalledWith(expect.objectContaining({ record_type: 'appointment' }));
  });

  it('requests geolocation only after an explicit click and searches with returned device coordinates', async () => {
    const geolocation = { getCurrentPosition: vi.fn((_success: PositionCallback) => undefined) };
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: geolocation });
    mocks.nearby.mockResolvedValue([{ place_id: 'place-1', name: 'Clinic', category: 'clinic', address: 'Street', latitude: 40, longitude: -70, distance_meters: null, rating: null, phone: null, maps_uri: null }]);
    renderPage(<NearbyHealthcarePage />);
    expect(geolocation.getCurrentPosition).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('Location search'), { target: { value: 'Boston' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search area' }));
    expect(mocks.resolveNearbyLocation).toHaveBeenCalledWith('Boston');
    expect((await screen.findAllByText('Clinic')).length).toBeGreaterThan(0);
    expect(mocks.nearby).toHaveBeenCalledWith('hospitals', 'hospital', { latitude: 42.36, longitude: -71.06 });
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect(geolocation.getCurrentPosition).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect(geolocation.getCurrentPosition).toHaveBeenCalledTimes(1);
  });

  it('runs nearby search with device coordinates and displays the selected area', async () => {
    const position = { coords: { latitude: 37.7749, longitude: -122.4194 } } as GeolocationPosition;
    const geolocation = { getCurrentPosition: vi.fn((success: PositionCallback) => success(position)) };
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: geolocation });
    mocks.nearby.mockResolvedValue([{ place_id: 'place-2', name: 'City Clinic', category: 'clinic', address: 'Market Street', latitude: 37.78, longitude: -122.42, distance_meters: 900, rating: null, phone: null, maps_uri: null }]);
    renderPage(<NearbyHealthcarePage />);
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect((await screen.findAllByText('City Clinic')).length).toBeGreaterThan(0);
    expect(screen.getByText('Search area:')).toBeTruthy();
    expect(mocks.nearby).toHaveBeenCalledWith('hospitals', 'hospital', { latitude: 37.7749, longitude: -122.4194 });
  });

  it('shows clear permission-denied guidance and does not request location again automatically', async () => {
    const denied = { code: 1, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 } as GeolocationPositionError;
    const geolocation = { getCurrentPosition: vi.fn((_success: PositionCallback, failure: PositionErrorCallback) => failure(denied)) };
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: geolocation });
    renderPage(<NearbyHealthcarePage />);
    expect(geolocation.getCurrentPosition).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect(await screen.findByText(/Location access was denied/)).toBeTruthy();
    expect(geolocation.getCurrentPosition).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect(geolocation.getCurrentPosition).toHaveBeenCalledTimes(1);
  });

  it('handles unsupported geolocation, unavailable positions and search failures', async () => {
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: undefined });
    const { unmount } = renderPage(<NearbyHealthcarePage />);
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect(await screen.findByText(/doesn't support location/)).toBeTruthy();
    unmount();

    const unavailable = { code: 2, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 } as GeolocationPositionError;
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: vi.fn((_success: PositionCallback, failure: PositionErrorCallback) => failure(unavailable)) } });
    const second = renderPage(<NearbyHealthcarePage />);
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect(await screen.findByText(/We couldn't determine your location/)).toBeTruthy();
    second.unmount();

    const timeout = { code: 3, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3 } as GeolocationPositionError;
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: vi.fn((_success: PositionCallback, failure: PositionErrorCallback) => failure(timeout)) } });
    const third = renderPage(<NearbyHealthcarePage />);
    fireEvent.click(screen.getByRole('button', { name: /Use my location/ }));
    expect(await screen.findByText(/Location request timed out/)).toBeTruthy();
    third.unmount();

    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: vi.fn() } });
    mocks.resolveNearbyLocation.mockRejectedValueOnce(new Error('provider details must stay private'));
    renderPage(<NearbyHealthcarePage />);
    fireEvent.change(screen.getByLabelText('Location search'), { target: { value: 'Unknown place' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search area' }));
    expect(await screen.findByText('Healthcare search is temporarily unavailable. Please try again.')).toBeTruthy();
    expect(screen.queryByText(/provider details must stay private/)).toBeNull();
  });

  it('refreshes results when the facility category changes and shows the no-results state', async () => {
    mocks.nearby.mockResolvedValue([]);
    renderPage(<NearbyHealthcarePage />);
    fireEvent.change(screen.getByLabelText('Location search'), { target: { value: 'Boston' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search area' }));
    expect(await screen.findByText('No facilities found')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Facility category'), { target: { value: 'pharmacy' } });
    expect(mocks.nearby).toHaveBeenCalledWith('pharmacies', 'pharmacy', { latitude: 42.36, longitude: -71.06 });
  });

  it('updates the current-user header data after profile save', async () => {
    const saved = { id: 'user-1', email: 'person@example.com', display_name: 'Updated', is_active: true, created_at: new Date().toISOString(), patient_profile: { ...profile, display_name: 'Updated', date_of_birth: '1990-01-02' } };
    mocks.profile.mockResolvedValue(saved); mocks.updateProfile.mockResolvedValue(saved);
    renderPage(<ProfilePage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit profile' }));
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Updated' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    expect(await screen.findByText('Profile updated.')).toBeTruthy();
    expect(mocks.updateUser).toHaveBeenCalledWith(expect.objectContaining({ display_name: 'Updated' }));
  });
});
