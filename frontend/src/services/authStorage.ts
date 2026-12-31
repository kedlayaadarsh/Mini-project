export const AUTH_TOKEN_STORAGE_KEY = 'medi_ai_access_token';

export function getAccessToken(): string | null {
  return sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
}

export function setAccessToken(token: string): void {
  sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
}

export function clearAccessToken(): void {
  sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
}
