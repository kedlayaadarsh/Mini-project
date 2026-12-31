import axios from 'axios';

import type { ApiErrorPayload } from '../types/api';
import { getAccessToken } from './authStorage';

const developmentApiBaseUrl = 'http://localhost:8000/api';
const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();

export class ApiError extends Error {
  readonly status: number | undefined;
  readonly payload: unknown;

  constructor(message: string, status?: number, payload?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.payload = payload;
  }
}

export const api = axios.create({
  baseURL: (configuredApiBaseUrl || (import.meta.env.DEV ? developmentApiBaseUrl : '')).replace(/\/+$/, ''),
  timeout: 15_000,
  headers: {
    Accept: 'application/json',
  },
});

api.interceptors.request.use((config) => {
  if (!configuredApiBaseUrl && !import.meta.env.DEV) {
    return Promise.reject(new ApiError('Backend API URL is not configured. Set VITE_API_BASE_URL in the deployment environment.'));
  }
  const token = getAccessToken();
  if (token) config.headers.set('Authorization', `Bearer ${token}`);
  else config.headers.delete('Authorization');
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError<ApiErrorPayload>(error)) {
      const payload = error.response?.data;
      const detail = payload?.detail;
      const message = typeof detail === 'string'
        ? detail
        : error.response
          ? `Request failed with status ${error.response.status}`
          : 'Unable to reach the Medi AI server';

      return Promise.reject(new ApiError(message, error.response?.status, payload));
    }

    return Promise.reject(new ApiError('An unexpected API error occurred'));
  },
);
