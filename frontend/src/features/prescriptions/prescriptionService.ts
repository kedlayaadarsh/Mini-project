import { api } from '../../services/api';

export type PrescriptionDocument = {
  id: string;
  document_type: string;
  original_filename: string;
  media_type: string;
  byte_size: number;
  processing_status: string;
  verification_status: string;
  created_at: string;
};

export type Prescription = {
  id: string;
  patient_profile_id: string;
  prescriber_name: string | null;
  issued_on: string | null;
  verification_status: string;
  created_at: string;
  updated_at: string;
  documents: PrescriptionDocument[];
};

export type PrescriptionPageParams = {
  limit: number;
  offset: number;
};

const ALL_PRESCRIPTIONS_PAGE_SIZE = 100;

export const prescriptionService = {
  async list(params: PrescriptionPageParams): Promise<Prescription[]> {
    const response = await api.get<Prescription[]>('/prescriptions', { params });
    return response.data;
  },

  async getById(prescriptionId: string): Promise<Prescription> {
    const response = await api.get<Prescription>(`/prescriptions/${encodeURIComponent(prescriptionId)}`);
    return response.data;
  },

  async listAll(): Promise<Prescription[]> {
    const prescriptions: Prescription[] = [];
    let offset = 0;

    while (true) {
      const page = await this.list({ limit: ALL_PRESCRIPTIONS_PAGE_SIZE, offset });
      prescriptions.push(...page);
      if (page.length < ALL_PRESCRIPTIONS_PAGE_SIZE) return prescriptions;
      offset += ALL_PRESCRIPTIONS_PAGE_SIZE;
    }
  },
};

export function formatPrescriptionDate(value: string | null): string {
  if (!value) return 'Not provided';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Not provided';
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date);
}

export function formatVerificationStatus(status: string): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}
