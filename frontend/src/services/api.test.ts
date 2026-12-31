import { afterEach, describe, expect, it } from 'vitest';

import { api } from './api';
import { AUTH_TOKEN_STORAGE_KEY } from './authStorage';

describe('central API client', () => {
  afterEach(() => sessionStorage.clear());

  it('attaches the session token as a bearer authorization header', async () => {
    sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'session-token-for-test');
    let authorizationHeader: string | undefined;

    await api.get('/auth/me', {
      adapter: async (config) => {
        const header = config.headers.get('Authorization');
        authorizationHeader = typeof header === 'string' ? header : undefined;
        return {
          data: {},
          status: 200,
          statusText: 'OK',
          headers: {},
          config,
        };
      },
    });

    expect(authorizationHeader).toBe('Bearer session-token-for-test');
  });

  it('uses the local fallback only during development', () => {
    const configuredUrl = import.meta.env.VITE_API_BASE_URL?.trim();
    expect(api.defaults.baseURL).toBe(configuredUrl || (import.meta.env.DEV ? 'http://localhost:8000/api' : ''));
  });
});
