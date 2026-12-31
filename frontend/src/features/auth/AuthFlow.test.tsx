import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

import App from '../../App';
import { ApiError } from '../../services/api';
import { AUTH_TOKEN_STORAGE_KEY } from '../../services/authStorage';

const authMocks = vi.hoisted(() => ({
  register: vi.fn(),
  login: vi.fn(),
  getCurrentUser: vi.fn(),
}));
const prescriptionMocks = vi.hoisted(() => ({
  list: vi.fn(),
  listAll: vi.fn(),
  getById: vi.fn(),
}));

vi.mock('./authService', () => ({ authService: authMocks }));
vi.mock('../prescriptions/prescriptionService', async (importOriginal) => {
  const original = await importOriginal<typeof import('../prescriptions/prescriptionService')>();
  return {
    ...original,
    prescriptionService: {
      ...original.prescriptionService,
      list: prescriptionMocks.list,
      listAll: prescriptionMocks.listAll,
      getById: prescriptionMocks.getById,
    },
  };
});

const user = {
  id: 'f6b729f5-0d9a-4aac-a232-96e7771a4494',
  email: 'user@example.com',
  display_name: 'User Name',
  is_active: true,
  created_at: '2026-01-01T12:00:00Z',
};

function fillLoginForm() {
  fireEvent.change(screen.getByLabelText('Email address'), { target: { value: 'user@example.com' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'password123' } });
}

function fillRegistrationForm() {
  fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'User Name' } });
  fireEvent.change(screen.getByLabelText('Email address'), { target: { value: 'user@example.com' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'password123' } });
  fireEvent.change(screen.getByLabelText('Confirm password'), { target: { value: 'password123' } });
}

describe('frontend authentication flow', () => {
  beforeEach(() => {
    sessionStorage.clear();
    window.history.replaceState({}, '', '/login');
    authMocks.register.mockReset();
    authMocks.login.mockReset();
    authMocks.getCurrentUser.mockReset();
    prescriptionMocks.list.mockReset();
    prescriptionMocks.listAll.mockReset().mockResolvedValue([]);
    prescriptionMocks.getById.mockReset();
  });

  afterEach(() => cleanup());

  it('registers with the backend contract and redirects without assuming a token', async () => {
    authMocks.register.mockResolvedValue(user);
    render(<App />);

    fireEvent.click(screen.getByRole('link', { name: 'Create one' }));
    fillRegistrationForm();
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));

    expect(await screen.findByText('Your account was created. You can now log in.')).toBeTruthy();
    expect(authMocks.register).toHaveBeenCalledWith({
      display_name: 'User Name',
      email: 'user@example.com',
      password: 'password123',
    });
    expect(sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBeNull();
  });

  it('shows duplicate email errors from the registration API', async () => {
    authMocks.register.mockRejectedValue(new ApiError('An account with this email already exists', 409));
    render(<App />);

    fireEvent.click(screen.getByRole('link', { name: 'Create one' }));
    fillRegistrationForm();
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));

    expect((await screen.findByRole('alert')).textContent).toContain('already exists');
  });

  it('logs in, stores the access token, and loads the authenticated user', async () => {
    authMocks.login.mockResolvedValue({ access_token: 'test-session-token', token_type: 'bearer' });
    authMocks.getCurrentUser.mockResolvedValue(user);
    render(<App />);

    fillLoginForm();
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeTruthy();
    expect(screen.getAllByText('User Name').length).toBeGreaterThan(0);
    expect(sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBe('test-session-token');
    expect(authMocks.getCurrentUser).toHaveBeenCalledTimes(1);
  });

  it('shows invalid credential errors and does not store a token', async () => {
    authMocks.login.mockRejectedValue(new ApiError('Invalid email or password', 401));
    render(<App />);

    fillLoginForm();
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }));

    expect((await screen.findByRole('alert')).textContent).toContain('Invalid email or password');
    expect(sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBeNull();
  });

  it('restores the user from a valid session token', async () => {
    sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'existing-session-token');
    authMocks.getCurrentUser.mockResolvedValue(user);
    window.history.replaceState({}, '', '/dashboard');

    render(<App />);

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeTruthy();
    expect(screen.getAllByText('User Name').length).toBeGreaterThan(0);
    expect(authMocks.getCurrentUser).toHaveBeenCalledTimes(1);
  });

  it.each(['/login', '/register'])('redirects an authenticated user away from %s', async (path) => {
    sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'existing-session-token');
    authMocks.getCurrentUser.mockResolvedValue(user);
    window.history.replaceState({}, '', path);

    render(<App />);

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeTruthy();
  });

  it('clears an invalid token and returns to login', async () => {
    sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, 'invalid-session-token');
    authMocks.getCurrentUser.mockRejectedValue(new ApiError('Unauthorized', 401));
    window.history.replaceState({}, '', '/dashboard');

    render(<App />);

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeTruthy();
    expect(sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBeNull();
  });

  it('redirects unauthenticated users from protected routes to login', async () => {
    window.history.replaceState({}, '', '/prescriptions');

    render(<App />);

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeTruthy();
  });

  it('logs out, clears the token, and redirects to login', async () => {
    authMocks.login.mockResolvedValue({ access_token: 'test-session-token', token_type: 'bearer' });
    authMocks.getCurrentUser.mockResolvedValue(user);
    render(<App />);

    fillLoginForm();
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }));
    await screen.findByRole('heading', { name: 'Dashboard' });
    fireEvent.click(screen.getAllByRole('button', { name: 'Log out' })[0]);

    await waitFor(() => expect(screen.getByRole('heading', { name: 'Log in' })).toBeTruthy());
    expect(sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBeNull();
  });
});
