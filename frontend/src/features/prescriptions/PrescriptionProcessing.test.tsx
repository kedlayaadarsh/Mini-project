import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

import { ApiError } from '../../services/api';
import { NewPrescriptionPage } from './NewPrescriptionPage';
import { PrescriptionProcessingPanel } from './PrescriptionProcessingPanel';
import { MAX_PRESCRIPTION_UPLOAD_BYTES, validatePrescriptionUpload } from './prescriptionProcessingService';

const mocks = vi.hoisted(() => ({
  patients: vi.fn(), upload: vi.fn(), runOCR: vi.fn(), extractMedicines: vi.fn(), getMedicineCandidates: vi.fn(), getMedicineInformation: vi.fn(), confirmMedicines: vi.fn(), downloadOriginal: vi.fn(),
}));

vi.mock('./patientService', () => ({ patientService: { list: mocks.patients } }));
vi.mock('./prescriptionProcessingService', async (importOriginal) => {
  const original = await importOriginal<typeof import('./prescriptionProcessingService')>();
  return { ...original, prescriptionProcessingService: { upload: mocks.upload, runOCR: mocks.runOCR, extractMedicines: mocks.extractMedicines, getMedicineCandidates: mocks.getMedicineCandidates, getMedicineInformation: mocks.getMedicineInformation, confirmMedicines: mocks.confirmMedicines, downloadOriginal: mocks.downloadOriginal } };
});

const profile = { id: 'patient-1', display_name: 'Taylor Patient', date_of_birth: null, relationship_label: 'self', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' };
const uploadedDoc = { id: 'doc-1', document_type: 'prescription', original_filename: 'rx.png', media_type: 'image/png', byte_size: 100, processing_status: 'uploaded', verification_status: 'pending', created_at: '2026-01-01T00:00:00Z' };
const candidate = { line_number: 2, source_text: 'Amox 500 mg', medicine_name: 'Amox', strength: '500 mg', dosage_form: null, dosage: null, frequency: null, duration: null, route: null, additional_instructions: null, uncertain_fields: ['frequency'], medicine_match: { status: 'candidate', candidates: [{ medicine_id: 'med-1', canonical_name: 'Amoxicillin', similarity_score: 91.2, dosage_form: 'capsule', route: 'oral' }], confirmed: false }, candidate_status: 'extracted', review_required: true, verified: false };
const extraction = { prescription_id: 'rx-1', extraction_status: 'needs_review', candidates: [candidate, { ...candidate, line_number: 3, source_text: 'Ibuprofen 200 mg', medicine_name: 'Ibuprofen', strength: '200 mg', medicine_match: { status: 'unmatched', candidates: [], confirmed: false } }], verified: false, review_notice: 'Review each candidate against the original prescription before confirming.' };

function renderUpload() {
  return render(<MemoryRouter initialEntries={['/prescriptions/new']}><Routes><Route path="/prescriptions/new" element={<NewPrescriptionPage />} /><Route path="/prescriptions/:id" element={<p>Uploaded prescription detail</p>} /></Routes></MemoryRouter>);
}

describe('prescription processing UI', () => {
  beforeEach(() => {
    mocks.patients.mockReset().mockResolvedValue([profile]);
    mocks.upload.mockReset();
    mocks.runOCR.mockReset().mockResolvedValue({ prescription_id: 'rx-1', extracted_text: '', processing_status: 'failed', verified: false });
    mocks.extractMedicines.mockReset().mockResolvedValue(extraction);
    mocks.getMedicineCandidates.mockReset().mockResolvedValue(extraction);
    mocks.getMedicineInformation.mockReset().mockResolvedValue({ medicine_id: 'med-1', status: 'found', generic_name: 'Synthetic generic name', brand_names: [], dosage_form: 'capsule', route: 'oral', category: null, uses: 'Synthetic sourced use text', mechanism: null, side_effects: null, precautions: null, contraindications: null, interactions: null, source_name: 'DailyMed (U.S. National Library of Medicine)', source_reference: 'https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=synthetic', source_published_date: null });
    mocks.confirmMedicines.mockReset();
    mocks.downloadOriginal.mockReset().mockResolvedValue(new Blob(['image']));
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: vi.fn(() => 'blob:preview') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: vi.fn() });
  });
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it('rejects empty and oversized files before submission', () => {
    expect(validatePrescriptionUpload({ name: 'empty.png', size: 0 })).toContain('empty');
    expect(validatePrescriptionUpload({ name: 'large.pdf', size: MAX_PRESCRIPTION_UPLOAD_BYTES + 1 })).toContain('10 MiB');
  });

  it('validates a selected file and reports upload failures', async () => {
    mocks.upload.mockRejectedValue(new ApiError('Upload rejected', 400));
    renderUpload();
    const input = await screen.findByTestId('prescription-file-input');
    fireEvent.change(input, { target: { files: [new File(['x'], 'notes.txt', { type: 'text/plain' })] } });
    expect(screen.getByRole('alert').textContent).toContain('Choose a PNG, JPEG, GIF, WebP, or PDF');
    fireEvent.change(input, { target: { files: [new File(['image'], 'scan.png', { type: 'image/png' })] } });
    fireEvent.click(screen.getByRole('button', { name: 'Upload prescription' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Upload rejected');
  });

  it('shows a clear error when patient profiles cannot be loaded', async () => {
    mocks.patients.mockRejectedValue(new ApiError('Profile service unavailable', 503));
    renderUpload();

    expect((await screen.findByRole('alert')).textContent).toContain('Profile service unavailable');
  });

  it('reports a missing self profile instead of asking the user to create one manually', async () => {
    mocks.patients.mockResolvedValue([{ ...profile, relationship_label: 'child' }]);
    renderUpload();

    expect((await screen.findByRole('alert')).textContent).toContain('Your self patient profile is unavailable');
    expect(screen.queryByText(/create a patient profile/i)).toBeNull();
  });

  it('uploads a selected file for the selected profile and navigates on success', async () => {
    const additionalProfile = { ...profile, id: 'patient-2', display_name: 'Family member', relationship_label: 'child' };
    mocks.patients.mockResolvedValue([additionalProfile, profile]);
    mocks.upload.mockResolvedValue({ prescription_id: 'rx-1', patient_profile_id: profile.id, document_id: 'doc-1', document_type: 'prescription', media_type: 'image/png', byte_size: 5 });
    renderUpload();
    fireEvent.change(await screen.findByTestId('prescription-file-input'), { target: { files: [new File(['image'], 'scan.png', { type: 'image/png' })] } });
    await waitFor(() => expect((screen.getByTestId('patient-profile-select') as HTMLSelectElement).value).toBe(profile.id));
    await waitFor(() => expect((screen.getByText('Taylor Patient').closest('option') as HTMLOptionElement).value).toBe(profile.id));
    fireEvent.click(screen.getByRole('button', { name: 'Upload prescription' }));
    await waitFor(() => expect(mocks.upload).toHaveBeenCalled());
    expect(await screen.findByText('Uploaded prescription detail')).toBeTruthy();
    expect(mocks.upload).toHaveBeenCalledWith(expect.any(File), profile.id, expect.any(Function));
  });

  it('shows extracted OCR text with an unverified label and handles OCR errors', async () => {
    mocks.runOCR.mockResolvedValue({ prescription_id: 'rx-1', extracted_text: 'Example medicine text', processing_status: 'processed', line_count: 1, segmentation_status: 'segmented', verified: false });
    mocks.extractMedicines.mockResolvedValue(extraction);
    const view = render(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);
    expect(await screen.findByText('Example medicine text')).toBeTruthy();
    expect(screen.getByText('AI-extracted · unverified')).toBeTruthy();
    expect(mocks.runOCR).toHaveBeenCalledWith('rx-1', 'printed', 'eng+fra');
    expect(mocks.extractMedicines).toHaveBeenCalledWith('rx-1');
    mocks.runOCR.mockRejectedValueOnce(new ApiError('OCR unavailable', 500));
    fireEvent.click(screen.getByRole('button', { name: 'Run OCR' }));
    expect((await screen.findByRole('status')).textContent).toContain('OCR unavailable');
    view.unmount();
  });

  it('renders candidates, edits fields, submits only explicitly confirmed entries once', async () => {
    mocks.runOCR.mockResolvedValue({ prescription_id: 'rx-1', extracted_text: 'Clinic heading\nAmox 500 mg\nIbuprofen 200 mg', processing_status: 'processed', line_count: 3, segmentation_status: 'segmented', verified: false });
    mocks.extractMedicines.mockResolvedValue(extraction);
    mocks.confirmMedicines.mockResolvedValue({ prescription_id: 'rx-1', medicines: [{ id: 'saved-1', line_number: 1, medicine_id: null, verified_medicine_name: 'Amoxicillin', verified_strength: '500 mg', verified_dosage: null, verified_frequency: 'twice daily', verified_duration: null, verified_route: null, verified_additional_instructions: null, verification_status: 'verified', verified_at: '2026-01-01T00:00:00Z' }], verified: true, review_notice: 'Verify each entry against the original prescription.' });
    render(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);
    await screen.findByText(/Clinic heading/);
    await screen.findByText(/Possible catalogue matches/);
    expect(mocks.runOCR).toHaveBeenCalledWith('rx-1', 'printed', 'eng+fra');
    expect(mocks.extractMedicines).toHaveBeenCalledWith('rx-1');
    expect(document.body.textContent).toContain('Amoxicillin (91.2/100 text similarity)');
    const names = screen.getAllByLabelText(/Medicine name candidate/);
    fireEvent.change(names[1], { target: { value: 'Ibuprofen' } });
    fireEvent.change(screen.getByLabelText('Frequency candidate 2'), { target: { value: 'twice daily' } });
    fireEvent.click(screen.getAllByRole('checkbox', { name: /I reviewed this candidate/ })[1]);
    fireEvent.click(screen.getByRole('button', { name: 'Confirm selected medicines' }));
    await screen.findByText('Confirmed medicines saved');
    expect(mocks.confirmMedicines).toHaveBeenCalledWith('rx-1', [expect.objectContaining({ candidate_index: 1, line_number: 3, confirmed: true, medicine_name: 'Ibuprofen', frequency: 'twice daily' })]);
    expect(mocks.confirmMedicines.mock.calls[0][1]).toHaveLength(1);
    expect((screen.getByRole('button', { name: 'Confirmation saved' }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Confirmation saved' }));
    expect(mocks.confirmMedicines).toHaveBeenCalledTimes(1);
  });

  it('keeps fuzzy matches unselected until the user chooses one, then loads sourced information', async () => {
    mocks.runOCR.mockResolvedValue({ prescription_id: 'rx-1', extracted_text: 'Amox 500 mg', processing_status: 'processed', line_count: 1, segmentation_status: 'segmented', verified: false });
    render(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);
    await screen.findByText('Extracted text');
    const matchChoice = await screen.findByRole('checkbox', { name: /Amoxicillin/ });
    expect((matchChoice as HTMLInputElement).checked).toBe(false);
    expect(screen.queryByText('General medicine information')).toBeNull();
    fireEvent.click(matchChoice);
    expect(await screen.findByText('Synthetic sourced use text')).toBeTruthy();
    expect(mocks.getMedicineInformation).toHaveBeenCalledWith('rx-1', 'med-1');
    expect((screen.getByLabelText('Medicine name candidate 1') as HTMLInputElement).value).toBe('Amoxicillin');
    expect((screen.getByLabelText('Strength candidate 1') as HTMLInputElement).value).toBe('500 mg');
    expect((screen.getByLabelText('Dosage form candidate 1') as HTMLInputElement).value).toBe('capsule');
    expect((screen.getByLabelText('Route candidate 1') as HTMLInputElement).value).toBe('oral');
    expect(screen.getByText(/AI candidates and catalogue matches are suggestions only/)).toBeTruthy();
  });

  it('keeps the review workflow available when a source lookup fails', async () => {
    mocks.runOCR.mockResolvedValue({ prescription_id: 'rx-1', extracted_text: 'Amox 500 mg', processing_status: 'processed', line_count: 1, segmentation_status: 'segmented', verified: false });
    mocks.getMedicineInformation.mockRejectedValue(new ApiError('Source lookup unavailable', 503));
    render(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);
    const matchChoice = await screen.findByRole('checkbox', { name: /Amoxicillin/ });
    fireEvent.click(matchChoice);
    expect(await screen.findByText(/Source lookup unavailable/)).toBeTruthy();
    expect(screen.getAllByRole('checkbox', { name: /I reviewed this candidate/ })).toHaveLength(2);
  });

  it('shows extraction errors and does not submit unselected candidates', async () => {
    mocks.runOCR.mockResolvedValue({ prescription_id: 'rx-1', extracted_text: 'Aspirin 81 mg', processing_status: 'processed', line_count: 1, segmentation_status: 'segmented', verified: false });
    mocks.extractMedicines.mockRejectedValue(new ApiError('No OCR result', 409));
    render(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);
    await waitFor(() => expect(screen.getAllByRole('alert').some((alert) => alert.textContent?.includes('No OCR result'))).toBe(true));
    expect(mocks.confirmMedicines).not.toHaveBeenCalled();
  });

  it('displays failures when loading existing candidates instead of swallowing them', async () => {
    mocks.getMedicineCandidates.mockRejectedValue(new ApiError('Candidate service unavailable', 503));
    render(<PrescriptionProcessingPanel document={{ ...uploadedDoc, processing_status: 'processed' }} prescriptionId="rx-1" />);

    expect((await screen.findByRole('alert')).textContent).toContain('Candidate service unavailable');
    expect(mocks.getMedicineCandidates).toHaveBeenCalledWith('rx-1');
  });

  it('explains that PDF OCR is unsupported', () => {
    render(<PrescriptionProcessingPanel document={{ ...uploadedDoc, media_type: 'application/pdf', original_filename: 'scan.pdf' }} prescriptionId="rx-1" />);
    expect(screen.getByText(/backend does not support OCR processing for PDF uploads/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Run OCR' })).toBeNull();
  });

  it('keeps the original visible and allows user-entered confirmation after empty OCR and no candidates', async () => {
    mocks.runOCR.mockResolvedValue({ prescription_id: 'rx-1', extracted_text: '', processing_status: 'failed', line_count: 0, segmentation_status: 'no_text_detected', verified: false });
    mocks.extractMedicines.mockResolvedValue({ prescription_id: 'rx-1', extraction_status: 'ocr_unavailable', candidates: [], verified: false, review_notice: 'Review the original.' });
    mocks.confirmMedicines.mockResolvedValue({ prescription_id: 'rx-1', medicines: [{ id: 'saved-1', line_number: 4, medicine_id: null, verified_medicine_name: 'User-entered medicine', verified_strength: null, verified_dosage: null, verified_frequency: null, verified_duration: null, verified_route: null, verified_additional_instructions: null, verification_status: 'verified', verified_at: '2026-01-01T00:00:00Z' }], verified: true, review_notice: 'Verify each entry.' });
    render(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);

    expect(await screen.findByAltText('Original prescription document')).toBeTruthy();
    expect(await screen.findByText(/No medicine candidates were returned/)).toBeTruthy();
    expect(screen.getByText(/No readable text was returned/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Add medicine manually' }));
    fireEvent.change(screen.getByLabelText('Source line number'), { target: { value: '4' } });
    fireEvent.change(screen.getByLabelText(/Medicine name/), { target: { value: 'User-entered medicine' } });
    fireEvent.change(screen.getByLabelText('Strength'), { target: { value: 'User-entered strength' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /I entered and verified these details/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirm selected medicines' }));

    expect(await screen.findByText('Confirmed medicines saved')).toBeTruthy();
    expect(mocks.confirmMedicines).toHaveBeenCalledWith('rx-1', [expect.objectContaining({
      candidate_index: 0,
      line_number: 4,
      manual_entry: true,
      confirmed: true,
      medicine_name: 'User-entered medicine',
      strength: 'User-entered strength',
      dosage: null,
      frequency: null,
    })]);
    expect(mocks.extractMedicines).toHaveBeenCalledWith('rx-1');
  });

  it('does not rerun automatic OCR on rerender of an uploaded prescription', async () => {
    mocks.runOCR.mockResolvedValue({ prescription_id: 'rx-1', extracted_text: 'Example line', processing_status: 'processed', line_count: 1, segmentation_status: 'segmented', verified: false });
    const view = render(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);
    await screen.findByText('Example line');
    view.rerender(<PrescriptionProcessingPanel document={uploadedDoc} prescriptionId="rx-1" />);

    await waitFor(() => expect(mocks.runOCR).toHaveBeenCalledTimes(1));
  });

  it('lets the user explicitly choose the handwritten TrOCR engine', async () => {
    render(<PrescriptionProcessingPanel document={{ ...uploadedDoc, processing_status: 'failed' }} prescriptionId="rx-1" />);
    fireEvent.change(screen.getByLabelText('OCR recognition mode'), { target: { value: 'handwritten' } });
    expect((screen.getByLabelText('OCR language') as HTMLSelectElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Run OCR' }));

    await waitFor(() => expect(mocks.runOCR).toHaveBeenCalledWith('rx-1', 'handwritten', 'eng+fra'));
  });
});
