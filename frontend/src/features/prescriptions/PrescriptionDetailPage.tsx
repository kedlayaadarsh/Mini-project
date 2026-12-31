import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { ApiError } from '../../services/api';
import { PrescriptionProcessingPanel } from './PrescriptionProcessingPanel';
import { formatPrescriptionDate, formatVerificationStatus, prescriptionService, type Prescription } from './prescriptionService';

export function PrescriptionDetailPage() {
  const { prescriptionId = '' } = useParams();
  const [prescription, setPrescription] = useState<Prescription | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState('');

  const loadPrescription = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage('');
    try {
      setPrescription(await prescriptionService.getById(prescriptionId));
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : 'Unable to load this prescription.');
    } finally {
      setIsLoading(false);
    }
  }, [prescriptionId]);

  useEffect(() => {
    void loadPrescription();
  }, [loadPrescription]);

  if (isLoading) {
    return <div aria-label="Loading prescription details" className="space-y-4" role="status"><div className="h-8 w-48 animate-pulse rounded bg-slate-200" /><div className="h-48 animate-pulse rounded-xl border border-slate-200 bg-white" /></div>;
  }

  if (errorMessage || !prescription) {
    return (
      <section className="rounded-xl border border-red-200 bg-red-50 p-5" role="alert">
        <p className="font-semibold text-red-900">Could not load prescription</p>
        <p className="mt-1 text-sm text-red-800">{errorMessage || 'Prescription not found.'}</p>
        <div className="mt-4 flex gap-3">
          <button className="rounded-lg border border-red-300 bg-white px-3 py-2 text-sm font-semibold text-red-800 hover:bg-red-100" onClick={() => void loadPrescription()} type="button">Try again</button>
          <Link className="rounded-lg px-3 py-2 text-sm font-semibold text-blue-800 hover:bg-white" to="/prescriptions">Back to prescriptions</Link>
        </div>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <Link className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700 hover:text-blue-900" to="/prescriptions"><span aria-hidden="true">←</span> Back to prescriptions</Link>

      <section className="ui-panel p-5 shadow-sm sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-5">
          <div>
            <p className="text-sm text-slate-500">Prescription record</p>
            <h2 className="mt-1 text-xl font-semibold text-slate-950">{prescription.prescriber_name || 'Prescription'}</h2>
          </div>
          <span className="rounded-full bg-slate-100 px-3 py-1.5 text-sm font-medium text-slate-700">{formatVerificationStatus(prescription.verification_status)}</span>
        </div>
        <dl className="grid gap-5 pt-5 sm:grid-cols-2">
          <div><dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Prescription date</dt><dd className="mt-1 text-sm text-slate-900">{formatPrescriptionDate(prescription.issued_on)}</dd></div>
          <div><dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Prescriber</dt><dd className="mt-1 text-sm text-slate-900">{prescription.prescriber_name || 'Not provided'}</dd></div>
          <div><dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Created</dt><dd className="mt-1 text-sm text-slate-900">{formatPrescriptionDate(prescription.created_at)}</dd></div>
          <div><dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Last updated</dt><dd className="mt-1 text-sm text-slate-900">{formatPrescriptionDate(prescription.updated_at)}</dd></div>
        </dl>
      </section>

      <section className="ui-panel p-5 shadow-sm sm:p-7">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-950">Associated documents</h2>
            <p className="mt-1 text-sm text-slate-600">Document metadata returned for this prescription.</p>
          </div>
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">{prescription.documents.length}</span>
        </div>
        {prescription.documents.length === 0 ? (
          <p className="mt-5 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600">No associated documents.</p>
        ) : (
          <ul className="mt-5 divide-y divide-slate-100">
            {prescription.documents.map((document) => (
              <li className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between" key={document.id}>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-900">{document.original_filename}</p>
                  <p className="mt-1 text-xs text-slate-500">{document.media_type} · {document.byte_size.toLocaleString()} bytes · Added {formatPrescriptionDate(document.created_at)}</p>
                </div>
                <div className="flex gap-2 text-xs">
                  <span className="rounded-full bg-slate-100 px-2.5 py-1.5 text-slate-700">Processing: {formatVerificationStatus(document.processing_status)}</span>
                  <span className="rounded-full bg-slate-100 px-2.5 py-1.5 text-slate-700">Review: {formatVerificationStatus(document.verification_status)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <PrescriptionProcessingPanel
        document={[...prescription.documents].sort((a, b) => b.created_at.localeCompare(a.created_at))[0]}
        prescriptionId={prescription.id}
      />
    </div>
  );
}
