import { Link } from 'react-router-dom';

import { formatPrescriptionDate, formatVerificationStatus, type Prescription } from './prescriptionService';

export function PrescriptionCard({ prescription }: { prescription: Prescription }) {
  const fileNames = prescription.documents.map((document) => document.original_filename);

  return (
    <article className="ui-panel p-4 shadow-sm transition hover:border-blue-200 sm:p-5">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="truncate font-semibold text-slate-950">{prescription.prescriber_name || 'Prescription'}</h3>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">{formatVerificationStatus(prescription.verification_status)}</span>
          </div>
          <dl className="mt-2 grid gap-x-6 gap-y-1 text-sm text-slate-600 sm:grid-cols-2">
            <div><dt className="inline font-medium text-slate-700">Prescription date: </dt><dd className="inline">{formatPrescriptionDate(prescription.issued_on)}</dd></div>
            <div><dt className="inline font-medium text-slate-700">Created: </dt><dd className="inline">{formatPrescriptionDate(prescription.created_at)}</dd></div>
            <div className="sm:col-span-2"><dt className="inline font-medium text-slate-700">Document: </dt><dd className="inline">{fileNames.length ? fileNames.join(', ') : 'No associated document'}</dd></div>
          </dl>
        </div>
        <Link className="inline-flex shrink-0 items-center justify-center rounded-lg border border-slate-300 px-3.5 py-2 text-sm font-semibold text-slate-700 hover:border-blue-300 hover:text-blue-800" to={`/prescriptions/${prescription.id}`}>View details</Link>
      </div>
    </article>
  );
}
