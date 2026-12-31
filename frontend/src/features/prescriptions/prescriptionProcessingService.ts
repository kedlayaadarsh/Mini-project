import type { AxiosProgressEvent } from 'axios';

import { api } from '../../services/api';
import type { PatientProfile } from './patientService';

export const MAX_PRESCRIPTION_UPLOAD_BYTES = 10 * 1024 * 1024;

export type PrescriptionUploadResponse = {
  prescription_id: string;
  patient_profile_id: string;
  document_id: string;
  document_type: string;
  media_type: string;
  byte_size: number;
};

export type PrescriptionOCRResponse = {
  prescription_id: string;
  extracted_text: string;
  processing_status: string;
  line_count: number;
  segmentation_status: 'segmented' | 'full_page_fallback' | 'no_text_detected';
  verified: boolean;
};

export type PrescriptionOCRMode = 'printed' | 'handwritten';
export type PrescriptionOCRLanguage = 'eng' | 'fra' | 'eng+fra';

export type MedicineMatchCandidate = {
  medicine_id: string;
  canonical_name: string;
  similarity_score: number;
  brand_name?: string | null;
  strength?: string | null;
  dosage_form?: string | null;
  route?: string | null;
};

export type MedicineExtractionCandidate = {
  line_number: number;
  source_text: string;
  medicine_name: string | null;
  strength: string | null;
  dosage_form: string | null;
  dosage: string | null;
  frequency: string | null;
  duration: string | null;
  route: string | null;
  additional_instructions: string | null;
  uncertain_fields: string[];
  medicine_match: {
    status: string;
    candidates: MedicineMatchCandidate[];
    confirmed: boolean;
  };
  candidate_status: string;
  review_required: boolean;
  verified: boolean;
};

export type MedicineInformation = {
  medicine_id: string;
  status: 'found' | 'not_found' | 'unavailable';
  generic_name: string;
  brand_names: string[];
  dosage_form: string | null;
  route: string | null;
  category: string | null;
  uses: string | null;
  mechanism: string | null;
  side_effects: string | null;
  precautions: string | null;
  contraindications: string | null;
  interactions: string | null;
  source_name: string | null;
  source_reference: string | null;
  source_published_date: string | null;
};

export type MedicineExtractionResponse = {
  prescription_id: string;
  extraction_status: string;
  candidates: MedicineExtractionCandidate[];
  verified: boolean;
  review_notice: string;
};

export type MedicineConfirmationInput = {
  candidate_index: number;
  line_number: number;
  confirmed: true;
  manual_entry?: boolean;
  medicine_name: string;
  medicine_id?: string | null;
  dosage_form?: string | null;
  strength?: string | null;
  dosage?: string | null;
  frequency?: string | null;
  duration?: string | null;
  route?: string | null;
  additional_instructions?: string | null;
};

export type ConfirmedMedicine = {
  id: string;
  line_number: number;
  medicine_id: string | null;
  verified_medicine_name: string;
  verified_dosage_form: string | null;
  verified_strength: string | null;
  verified_dosage: string | null;
  verified_frequency: string | null;
  verified_duration: string | null;
  verified_route: string | null;
  verified_additional_instructions: string | null;
  verification_status: string;
  verified_at: string;
};

export type MedicineConfirmationResponse = {
  prescription_id: string;
  medicines: ConfirmedMedicine[];
  verified: true;
  review_notice: string;
};

export const prescriptionProcessingService = {
  async upload(
    file: File,
    patientProfileId: string,
    onProgress?: (percentage: number) => void,
  ): Promise<PrescriptionUploadResponse> {
    const formData = new FormData();
    formData.append('patient_profile_id', patientProfileId);
    formData.append('file', file);
    const response = await api.post<PrescriptionUploadResponse>('/prescriptions', formData, {
      onUploadProgress: (event: AxiosProgressEvent) => {
        if (event.total) onProgress?.(Math.round((event.loaded / event.total) * 100));
      },
    });
    return response.data;
  },

  async runOCR(
    prescriptionId: string,
    mode: PrescriptionOCRMode = 'printed',
    language: PrescriptionOCRLanguage = 'eng+fra',
  ): Promise<PrescriptionOCRResponse> {
    const response = await api.post<PrescriptionOCRResponse>(
      `/prescriptions/${encodeURIComponent(prescriptionId)}/ocr`,
      undefined,
      { params: { mode, language } },
    );
    return response.data;
  },

  async extractMedicines(prescriptionId: string): Promise<MedicineExtractionResponse> {
    const response = await api.post<MedicineExtractionResponse>(`/prescriptions/${encodeURIComponent(prescriptionId)}/medicine-extraction`);
    return response.data;
  },

  async getMedicineCandidates(prescriptionId: string): Promise<MedicineExtractionResponse> {
    const response = await api.get<MedicineExtractionResponse>(`/prescriptions/${encodeURIComponent(prescriptionId)}/medicine-extraction`);
    return response.data;
  },

  async getMedicineInformation(prescriptionId: string, medicineId: string): Promise<MedicineInformation> {
    const response = await api.get<MedicineInformation>(
      `/prescriptions/${encodeURIComponent(prescriptionId)}/medicine-information/${encodeURIComponent(medicineId)}`,
    );
    return response.data;
  },

  async confirmMedicines(
    prescriptionId: string,
    confirmations: MedicineConfirmationInput[],
  ): Promise<MedicineConfirmationResponse> {
    const response = await api.post<MedicineConfirmationResponse>(
      `/prescriptions/${encodeURIComponent(prescriptionId)}/medicine-confirmations`,
      { confirmations },
    );
    return response.data;
  },

  async downloadOriginal(prescriptionId: string): Promise<Blob> {
    const response = await api.get<Blob>(`/prescriptions/${encodeURIComponent(prescriptionId)}/document`, {
      responseType: 'blob',
    });
    return response.data;
  },
};

export function validatePrescriptionUpload(file: Pick<File, 'name' | 'size'>): string | null {
  const extension = file.name.split('.').pop()?.toLowerCase();
  const supportedExtensions = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'pdf']);
  if (!extension || !supportedExtensions.has(extension)) {
    return 'Choose a PNG, JPEG, GIF, WebP, or PDF file.';
  }
  if (file.size <= 0) return 'The selected file is empty.';
  if (file.size > MAX_PRESCRIPTION_UPLOAD_BYTES) return 'Files must be 10 MiB or smaller.';
  return null;
}

export function isImageDocument(mediaType: string): boolean {
  return ['image/png', 'image/jpeg', 'image/gif', 'image/webp'].includes(mediaType.toLowerCase());
}

export function isPdfDocument(mediaType: string): boolean {
  return mediaType.toLowerCase() === 'application/pdf';
}

export function profileOptionLabel(profile: PatientProfile): string {
  return profile.display_name;
}
