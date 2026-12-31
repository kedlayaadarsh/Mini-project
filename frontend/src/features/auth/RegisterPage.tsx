import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { ApiError } from '../../services/api';
import { AuthPageLayout } from './AuthPageLayout';
import { authService } from './authService';

export function RegisterPage() {
  const navigate = useNavigate();
  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage('');
    if (password.length < 8) {
      setErrorMessage('Password must be at least 8 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setErrorMessage('Passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      await authService.register({
        display_name: displayName.trim(),
        email: email.trim(),
        password,
      });
      navigate('/login', { replace: true, state: { registered: true } });
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : 'Unable to create your account right now. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <AuthPageLayout title="Create your account" description="Set up an account to organize your care information.">
      <form className="space-y-4" onSubmit={handleSubmit}>
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-800" htmlFor="register-name">Display name</label>
          <input
            autoComplete="name"
            className="w-full rounded-lg border border-slate-300 px-3.5 py-3 text-slate-950 outline-none transition focus:border-blue-600 focus:ring-4 focus:ring-blue-100"
            id="register-name"
            maxLength={200}
            onChange={(event) => setDisplayName(event.target.value)}
            required
            value={displayName}
          />
        </div>
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-800" htmlFor="register-email">Email address</label>
          <input
            autoComplete="email"
            className="w-full rounded-lg border border-slate-300 px-3.5 py-3 text-slate-950 outline-none transition focus:border-blue-600 focus:ring-4 focus:ring-blue-100"
            id="register-email"
            onChange={(event) => setEmail(event.target.value)}
            required
            type="email"
            value={email}
          />
        </div>
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-800" htmlFor="register-password">Password</label>
          <input
            autoComplete="new-password"
            className="w-full rounded-lg border border-slate-300 px-3.5 py-3 text-slate-950 outline-none transition focus:border-blue-600 focus:ring-4 focus:ring-blue-100"
            id="register-password"
            minLength={8}
            onChange={(event) => setPassword(event.target.value)}
            required
            type={showPassword ? 'text' : 'password'}
            value={password}
          />
          <p className="mt-1.5 text-xs text-slate-500">Use at least 8 characters.</p>
        </div>
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-800" htmlFor="register-confirm-password">Confirm password</label>
          <input
            autoComplete="new-password"
            className="w-full rounded-lg border border-slate-300 px-3.5 py-3 text-slate-950 outline-none transition focus:border-blue-600 focus:ring-4 focus:ring-blue-100"
            id="register-confirm-password"
            onChange={(event) => setConfirmPassword(event.target.value)}
            required
            type={showPassword ? 'text' : 'password'}
            value={confirmPassword}
          />
        </div>
        <button
          aria-pressed={showPassword}
          className="text-sm font-semibold text-blue-700 hover:text-blue-900"
          onClick={() => setShowPassword((visible) => !visible)}
          type="button"
        >
          {showPassword ? 'Hide passwords' : 'Show passwords'}
        </button>
        {errorMessage && <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{errorMessage}</p>}
        <button
          className="flex w-full items-center justify-center rounded-lg bg-blue-700 px-4 py-3 font-semibold text-white transition hover:bg-blue-800 focus:outline-none focus:ring-4 focus:ring-blue-200 disabled:cursor-not-allowed disabled:opacity-60"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting ? 'Creating account…' : 'Create account'}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-600">
        Already have an account? <Link className="font-semibold text-blue-700 hover:text-blue-900" to="/login">Log in</Link>
      </p>
    </AuthPageLayout>
  );
}
