import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';

import { LoginPage } from '../features/auth/LoginPage';
import { RegisterPage } from '../features/auth/RegisterPage';
import { NewPrescriptionPage } from '../features/prescriptions/NewPrescriptionPage';
import { PrescriptionsPage } from '../features/prescriptions/PrescriptionsPage';
import { PrescriptionDetailPage } from '../features/prescriptions/PrescriptionDetailPage';
import { DashboardPage } from '../pages/DashboardPage';
import { NotFoundPage } from '../pages/NotFoundPage';
import { RemindersPage } from '../features/workspace/RemindersPage';
import { AppointmentsPage } from '../features/workspace/AppointmentsPage';
import { DocumentsPage } from '../features/workspace/DocumentsPage';
import { HealthRecordsPage } from '../features/workspace/HealthRecordsPage';
import { ProfilePage } from '../features/workspace/ProfilePage';
import { GuestRoute, ProtectedRoute } from '../features/auth/ProtectedRoute';

const NearbyHealthcarePage = lazy(() =>
  import('../features/workspace/NearbyHealthcarePage').then((module) => ({
    default: module.NearbyHealthcarePage,
  })),
);

export function AppRouter() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route element={<GuestRoute />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
      </Route>
      <Route element={<ProtectedRoute />}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/prescriptions" element={<PrescriptionsPage />} />
        <Route path="/prescriptions/new" element={<NewPrescriptionPage />} />
        <Route path="/prescriptions/:prescriptionId" element={<PrescriptionDetailPage />} />
        <Route path="/medicine-reminders" element={<RemindersPage />} />
        <Route path="/reminders" element={<RemindersPage />} />
        <Route path="/appointments" element={<AppointmentsPage />} />
        <Route path="/medical-documents" element={<DocumentsPage />} />
        <Route path="/documents" element={<DocumentsPage />} />
        <Route
          path="/nearby-healthcare"
          element={
            <Suspense fallback={<div className="p-6 text-sm text-slate-600" role="status">Loading map…</div>}>
              <NearbyHealthcarePage />
            </Suspense>
          }
        />
        <Route path="/health-records" element={<HealthRecordsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
