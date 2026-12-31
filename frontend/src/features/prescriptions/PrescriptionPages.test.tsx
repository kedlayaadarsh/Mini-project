import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';

import App from '../../App';
import { ApiError } from '../../services/api';
import { AUTH_TOKEN_STORAGE_KEY } from '../../services/authStorage';

const mocks = vi.hoisted(() => ({
  getCurrentUser: vi.fn(),
  list: vi.fn(),
  listAll: vi.fn(),
  getById: vi.fn(),
  patients: vi.fn(),
  upload: vi.fn(),
  downloadOriginal: vi.fn(),
  runOCR: vi.fn(),
  extractMedicines: vi.fn(),
  dashboard: vi.fn(),
  appointments: vi.fn(),
  todayReminders: vi.fn(),
  reminders: vi.fn(),
  eligibleMedicines: vi.fn(),
  documents: vi.fn(),
  profile: vi.fn(),
  healthRecords: vi.fn(),
  nearby: vi.fn(),
  resolveNearbyLocation: vi.fn(),
}));

vi.mock('../auth/authService', () => ({
  authService: { register: vi.fn(), login: vi.fn(), getCurrentUser: mocks.getCurrentUser },
}));

vi.mock('./prescriptionService', async (importOriginal) => {
  const original = await importOriginal<typeof import('./prescriptionService')>();
  return {
    ...original,
    prescriptionService: {
      ...original.prescriptionService,
      list: mocks.list,
      listAll: mocks.listAll,
      getById: mocks.getById,
    },
  };
});

vi.mock('./patientService', () => ({ patientService: { list: mocks.patients } }));
vi.mock('./prescriptionProcessingService', async (importOriginal) => {
  const original = await importOriginal<typeof import('./prescriptionProcessingService')>();
  return {
    ...original,
    prescriptionProcessingService: {
      ...original.prescriptionProcessingService,
      upload: mocks.upload,
      downloadOriginal: mocks.downloadOriginal,
      runOCR: mocks.runOCR,
      extractMedicines: mocks.extractMedicines,
    },
  };
});
vi.mock('../workspace/workspaceService', () => ({ workspaceService: {
  dashboard: mocks.dashboard,
  appointments: mocks.appointments,
  todayReminders: mocks.todayReminders,
  reminders: mocks.reminders,
  eligibleMedicines: mocks.eligibleMedicines,
  documents: mocks.documents,
  profile: mocks.profile,
  healthRecords: mocks.healthRecords,
  nearby: mocks.nearby,
  resolveNearbyLocation: mocks.resolveNearbyLocation,
} }));

const user = {
  id: '8c2674a5-e01d-4bba-bafb-7b16c95510f2',
  email: 'patient@example.com',
  display_name: 'Riley Patient',
  is_active: true,
  created_at: '2026-01-01T00:00:00Z',
};

const prescription = {
  id: 'd2ac6e58-5509-468e-9f3a-6e5d793cfb8f',
  patient_profile_id: 'f662fa2f-cdbe-49f0-a84d-b1fe7390b122',
  prescriber_name: 'Dr Example',
  issued_on: '2026-02-03',
  verification_status: 'pending',
  created_at: '2026-02-04T10:00:00Z',
  updated_at: '2026-02-04T10:00:00Z',
  documents: [{
    id: '987db758-1f6a-4139-ae6b-6a1448c741ef',
    document_type: 'prescription',
    original_filename: 'clinic-note.pdf',
    media_type: 'application/pdf',
    byte_size: 1024,
    processing_status: 'uploaded',
    verification_status: 'pending',
    created_at: '2026-02-04T10:00:00Z',
  }],
};
const dashboardSummary = {
  prescription_count: 0, active_reminder_count: 0, upcoming_appointment_count: 0, document_count: 0,
  today_reminders: [], upcoming_appointments: [], recent_prescriptions: [], recent_documents: [],
};

function openAuthenticatedRoute(path: string) {
  sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'frontend-test-token');
  window.history.replaceState({}, '', path);
  return render(<App />);
}

describe('dashboard and prescription pages', () => {
  beforeEach(() => {
    sessionStorage.clear();
    window.history.replaceState({}, '', '/dashboard');
    mocks.getCurrentUser.mockReset().mockResolvedValue(user);
    mocks.list.mockReset();
    mocks.listAll.mockReset();
    mocks.getById.mockReset();
    mocks.patients.mockReset();
    mocks.upload.mockReset();
    mocks.downloadOriginal.mockReset().mockResolvedValue(new Blob(['document']));
    mocks.runOCR.mockReset().mockResolvedValue({ prescription_id: prescription.id, extracted_text: '', processing_status: 'failed', verified: false });
    mocks.extractMedicines.mockReset().mockResolvedValue({ prescription_id: prescription.id, extraction_status: 'no_candidates', candidates: [], verified: false, review_notice: '' });
    mocks.dashboard.mockReset().mockResolvedValue(dashboardSummary);
    mocks.appointments.mockReset().mockResolvedValue([]);
    mocks.todayReminders.mockReset().mockResolvedValue([]);
    mocks.reminders.mockReset().mockResolvedValue([]);
    mocks.eligibleMedicines.mockReset().mockResolvedValue([]);
    mocks.documents.mockReset().mockResolvedValue([]);
    mocks.profile.mockReset();
    mocks.healthRecords.mockReset().mockResolvedValue([]);
    mocks.nearby.mockReset().mockResolvedValue([]);
    mocks.resolveNearbyLocation.mockReset().mockResolvedValue({ formatted_address: 'Boston, MA, USA', latitude: 42.36, longitude: -71.06 });
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:page-test') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
    Object.defineProperty(window, 'scrollTo', { configurable: true, value: vi.fn() });
  });

  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it('shows dashboard loading state while prescription count is loading', async () => {
    let resolveSummary!: (value: typeof dashboardSummary) => void;
    mocks.dashboard.mockReturnValue(new Promise((resolve) => { resolveSummary = resolve; }));
    openAuthenticatedRoute('/dashboard');

    expect(await screen.findByLabelText('Loading total prescriptions')).toBeTruthy();
    resolveSummary(dashboardSummary);
    expect(await screen.findByText('Total prescriptions')).toBeTruthy();
    expect(await screen.findByText('No prescriptions yet.')).toBeTruthy();
  });

  it('calculates the dashboard count and recent records from API data', async () => {
    mocks.dashboard.mockResolvedValue({ ...dashboardSummary, prescription_count: 1, recent_prescriptions: [{ id: prescription.id, prescriber_name: 'Dr Example', issued_on: prescription.issued_on, created_at: prescription.created_at, documents: [] }] });
    openAuthenticatedRoute('/dashboard');

    const prescriptionStat = await screen.findByRole('link', { name: /Total prescriptions/ });
    await waitFor(() => expect(prescriptionStat.textContent).toContain('1'));
    expect(screen.getByText('Recently added prescriptions')).toBeTruthy();
    expect(screen.getByText('Dr Example')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'View all' }).getAttribute('href')).toBe('/prescriptions');
  });

  it('resolves the dashboard locality and sends its coordinates to nearby healthcare search', async () => {
    mocks.nearby.mockResolvedValue([{ place_id: 'near-1', name: 'Boston Hospital', category: 'hospital', address: null, latitude: 42.36, longitude: -71.06, distance_meters: null, rating: null, phone: null, maps_uri: null }]);
    openAuthenticatedRoute('/dashboard');
    fireEvent.change(await screen.findByLabelText('Hospital location'), { target: { value: 'Boston' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search nearby hospitals' }));
    expect(await screen.findByText('Boston Hospital')).toBeTruthy();
    expect(mocks.resolveNearbyLocation).toHaveBeenCalledWith('Boston');
    expect(mocks.nearby).toHaveBeenCalledWith('hospitals', 'hospital', { latitude: 42.36, longitude: -71.06 });
  });

  it('renders prescriptions using fields from the backend response', async () => {
    mocks.list.mockResolvedValue([prescription]);
    openAuthenticatedRoute('/prescriptions');

    expect(await screen.findByText('Dr Example')).toBeTruthy();
    expect(screen.getByText('clinic-note.pdf')).toBeTruthy();
    expect(screen.getByText('Pending')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'View details' }).getAttribute('href')).toBe(`/prescriptions/${prescription.id}`);
    expect(mocks.list).toHaveBeenCalledWith({ limit: 20, offset: 0 });
  });

  it('shows the prescription list empty state', async () => {
    mocks.list.mockResolvedValue([]);
    openAuthenticatedRoute('/prescriptions');

    expect(await screen.findByText('No prescriptions yet')).toBeTruthy();
  });

  it('shows an API error and retries the prescription list', async () => {
    mocks.list.mockRejectedValueOnce(new ApiError('Service unavailable', 503)).mockResolvedValueOnce([prescription]);
    openAuthenticatedRoute('/prescriptions');

    expect(await screen.findByText('Service unavailable')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Dr Example')).toBeTruthy();
  });

  it('renders prescription and associated document details', async () => {
    mocks.getById.mockResolvedValue(prescription);
    openAuthenticatedRoute(`/prescriptions/${prescription.id}`);

    expect(await screen.findByText('clinic-note.pdf')).toBeTruthy();
    expect(screen.getByText('application/pdf · 1,024 bytes · Added Feb 4, 2026')).toBeTruthy();
    expect(screen.getByRole('link', { name: /Back to prescriptions/ })).toBeTruthy();
    expect(screen.queryByText(/storage_key|storage path/i)).toBeNull();
    expect(mocks.getById).toHaveBeenCalledWith(prescription.id);
  });

  it('filters actual prescription records through the header search', async () => {
    mocks.dashboard.mockResolvedValue(dashboardSummary);
    mocks.listAll.mockResolvedValue([prescription]);
    openAuthenticatedRoute('/dashboard');

    const searchInputs = await screen.findAllByRole('searchbox', { name: 'Search prescriptions' });
    fireEvent.change(searchInputs[0], { target: { value: 'clinic-note' } });
    fireEvent.submit(searchInputs[0].closest('form')!);

    expect(await screen.findByText(/Search results for “clinic-note”/)).toBeTruthy();
    expect(screen.getByText('clinic-note.pdf')).toBeTruthy();
    expect(mocks.listAll).toHaveBeenCalled();
  });

  it('collapses the desktop sidebar while retaining accessible navigation labels', async () => {
    mocks.dashboard.mockResolvedValue(dashboardSummary);
    openAuthenticatedRoute('/dashboard');
    const collapse = await screen.findByRole('button', { name: 'Collapse sidebar' });
    fireEvent.click(collapse);

    expect(screen.getByRole('button', { name: 'Expand sidebar' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Prescriptions' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Nearby healthcare' }).getAttribute('title')).toBe('Nearby healthcare');
  });

  it('opens and closes the mobile navigation after choosing a destination', async () => {
    mocks.dashboard.mockResolvedValue(dashboardSummary);
    openAuthenticatedRoute('/dashboard');
    fireEvent.click(await screen.findByRole('button', { name: 'Open navigation' }));
    const drawer = await screen.findByRole('dialog', { name: 'Mobile navigation drawer' });
    fireEvent.click(within(drawer).getByRole('link', { name: 'Appointments' }));

    expect(await screen.findAllByRole('heading', { name: 'Appointments' })).toHaveLength(2);
    expect(screen.queryByRole('dialog', { name: 'Mobile navigation drawer' })).toBeNull();
    expect(await screen.findByText('No appointments in this view.')).toBeTruthy();
  });

  it('serves the requested reminder and document route aliases', async () => {
    mocks.patients.mockResolvedValue([]);
    openAuthenticatedRoute('/reminders');
    expect(await screen.findByText('No reminders have been created.')).toBeTruthy();
    cleanup();

    openAuthenticatedRoute('/documents');
    expect(await screen.findByRole('heading', { name: 'Your documents' })).toBeTruthy();
    expect(await screen.findAllByRole('heading', { name: 'Medical documents' })).toHaveLength(2);
  });

  it('keeps the authenticated profile menu and logout action available', async () => {
    mocks.dashboard.mockResolvedValue(dashboardSummary);
    openAuthenticatedRoute('/dashboard');
    fireEvent.click(await screen.findByRole('button', { name: /Riley Patient/ }));
    expect(screen.getByRole('menu')).toBeTruthy();
    fireEvent.click(screen.getByRole('menuitem', { name: 'Log out' }));

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeTruthy();
  });

  it('navigates through the real detail route and requests the uploaded prescription ID', async () => {
    mocks.patients.mockResolvedValue([{
      id: prescription.patient_profile_id,
      display_name: 'Riley Patient',
      date_of_birth: null,
      relationship_label: 'self',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    }]);
    mocks.upload.mockResolvedValue({ prescription_id: prescription.id });
    mocks.getById.mockResolvedValue(prescription);
    openAuthenticatedRoute('/prescriptions/new');

    fireEvent.change(await screen.findByTestId('prescription-file-input'), {
      target: { files: [new File(['scan'], 'scan.png', { type: 'image/png' })] },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Upload prescription' }));

    expect(await screen.findByText('clinic-note.pdf')).toBeTruthy();
    expect(window.location.pathname).toBe(`/prescriptions/${prescription.id}`);
    expect(mocks.getById).toHaveBeenCalledWith(prescription.id);
  });

  it('shows a prescription detail error with a retry action', async () => {
    mocks.getById.mockRejectedValueOnce(new ApiError('Prescription not found', 404)).mockResolvedValueOnce(prescription);
    openAuthenticatedRoute(`/prescriptions/${prescription.id}`);

    expect(await screen.findByText('Prescription not found')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('clinic-note.pdf')).toBeTruthy();
  });
});
