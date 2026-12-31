import { api } from '../../services/api';

export type PatientProfile = {
  id: string;
  display_name: string;
  date_of_birth: string | null;
  relationship_label: string | null;
  created_at: string;
  updated_at: string;
};

export const patientService = {
  async list(): Promise<PatientProfile[]> {
    const response = await api.get<PatientProfile[]>('/patients');
    return response.data;
  },
};
