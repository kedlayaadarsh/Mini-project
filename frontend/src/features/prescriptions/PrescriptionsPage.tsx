import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { PrescriptionCard } from './PrescriptionCard';
import { prescriptionService, type Prescription } from './prescriptionService';
import { ApiError } from '../../services/api';

export function PrescriptionsPage() {
  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [page, setPage] = useState(0);
  const [hasNextPage, setHasNextPage] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState('');
  const pageSize = 20;
  const [searchParams] = useSearchParams();
  const searchQuery = searchParams.get('q')?.trim() ?? '';

  const loadPage = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage('');
    try {
      if (searchQuery) {
        const all = await prescriptionService.listAll();
        const query = searchQuery.toLocaleLowerCase();
        const results = all.filter((prescription) => [
          prescription.prescriber_name ?? '',
          prescription.issued_on ?? '',
          prescription.verification_status,
          ...prescription.documents.map((document) => `${document.original_filename} ${document.document_type}`),
        ].some((value) => value.toLocaleLowerCase().includes(query)));
        setPrescriptions(results);
        setHasNextPage(false);
      } else {
        const result = await prescriptionService.list({ limit: pageSize, offset: page * pageSize });
        setPrescriptions(result);
        setHasNextPage(result.length === pageSize);
      }
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : 'Unable to load prescriptions.');
    } finally {
      setIsLoading(false);
    }
  }, [page, searchQuery]);

  useEffect(() => {
    void loadPage();
  }, [loadPage]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <p className="text-sm text-slate-600">{searchQuery ? `Search results for “${searchQuery}”` : 'Prescription records associated with your patient profiles.'}</p>
        <Link className="inline-flex items-center justify-center rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800" to="/prescriptions/new">Upload prescription</Link>
      </div>

      {isLoading && (
        <div aria-label="Loading prescriptions" className="space-y-3" role="status">
          {[0, 1, 2, 3].map((item) => <div className="h-28 animate-pulse rounded-xl border border-slate-200 bg-white" key={item} />)}
        </div>
      )}

      {!isLoading && errorMessage && (
        <section className="rounded-xl border border-red-200 bg-red-50 p-5" role="alert">
          <p className="font-semibold text-red-900">Could not load prescriptions</p>
          <p className="mt-1 text-sm text-red-800">{errorMessage}</p>
          <button className="mt-4 rounded-lg border border-red-300 bg-white px-3 py-2 text-sm font-semibold text-red-800 hover:bg-red-100" onClick={() => void loadPage()} type="button">Try again</button>
        </section>
      )}

      {!isLoading && !errorMessage && prescriptions.length === 0 && (
        <section className="rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
          <h2 className="text-lg font-semibold text-slate-950">{searchQuery ? 'No matching prescriptions' : 'No prescriptions yet'}</h2>
          <p className="mt-2 text-sm text-slate-600">{searchQuery ? 'Try another name, document, date, or status.' : 'Upload a prescription to see its record here.'}</p>
          {!searchQuery && <Link className="mt-5 inline-flex rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800" to="/prescriptions/new">Upload prescription</Link>}
        </section>
      )}

      {!isLoading && !errorMessage && prescriptions.length > 0 && (
        <>
          <div className="space-y-3">{prescriptions.map((prescription) => <PrescriptionCard key={prescription.id} prescription={prescription} />)}</div>
          {!searchQuery && <nav aria-label="Prescription pages" className="flex items-center justify-between border-t border-slate-200 pt-4">
            <button className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-50" disabled={page === 0} onClick={() => setPage((current) => Math.max(0, current - 1))} type="button">Previous</button>
            <span className="text-sm text-slate-600">Page {page + 1}</span>
            <button className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-50" disabled={!hasNextPage} onClick={() => setPage((current) => current + 1)} type="button">Next</button>
          </nav>}
        </>
      )}
    </div>
  );
}
