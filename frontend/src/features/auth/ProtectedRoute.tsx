import { Navigate, Outlet } from 'react-router-dom';

import { AuthenticatedLayout } from '../../components/AuthenticatedLayout';
import { useAuth } from './AuthContext';

export function AuthLoadingScreen() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-6" role="status">
      <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-5 py-4 text-sm font-medium text-slate-700 shadow-sm">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-blue-700 border-t-transparent" />
        Checking your session…
      </div>
    </main>
  );
}

export function ProtectedRoute() {
  const { user, isLoading } = useAuth();

  if (isLoading) return <AuthLoadingScreen />;
  if (!user) return <Navigate to="/login" replace />;
  return <AuthenticatedLayout />;
}

export function GuestRoute() {
  const { user, isLoading } = useAuth();
  if (isLoading) return <AuthLoadingScreen />;
  if (user) return <Navigate to="/dashboard" replace />;
  return <Outlet />;
}
