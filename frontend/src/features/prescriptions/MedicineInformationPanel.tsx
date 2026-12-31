import { useEffect, useState } from 'react';

import { ApiError } from '../../services/api';
import {
  prescriptionProcessingService,
  type MedicineInformation,
} from './prescriptionProcessingService';

type Props = { prescriptionId: string; medicineId: string };

const informationFields: Array<[keyof MedicineInformation, string]> = [
  ['category', 'Category'],
  ['uses', 'Common uses'],
  ['mechanism', 'Mechanism of action'],
  ['side_effects', 'Common side effects'],
  ['precautions', 'Precautions'],
  ['contraindications', 'Contraindications'],
  ['interactions', 'Interactions'],
];

export function MedicineInformationPanel({ prescriptionId, medicineId }: Props) {
  const [information, setInformation] = useState<MedicineInformation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    setInformation(null);
    void prescriptionProcessingService.getMedicineInformation(prescriptionId, medicineId)
      .then((result) => { if (active) setInformation(result); })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof ApiError ? reason.message : 'Medicine information is temporarily unavailable.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [medicineId, prescriptionId]);

  return (
    <aside aria-label="General medicine information" className="mt-4 rounded-lg border border-blue-100 bg-blue-50/40 p-4">
      <h4 className="font-semibold text-slate-900">General medicine information</h4>
      <p className="mt-1 text-xs text-slate-600">Catalogue information is separate from the instructions on this prescription.</p>
      {loading && <p className="mt-3 text-sm text-slate-600" role="status">Loading sourced information…</p>}
      {!loading && error && <p className="mt-3 text-sm text-amber-800" role="status">{error} You can continue reviewing the prescription.</p>}
      {!loading && !error && information?.status === 'unavailable' && <p className="mt-3 text-sm text-amber-800" role="status">The information source is temporarily unavailable. You can continue without it.</p>}
      {!loading && !error && information?.status === 'not_found' && <p className="mt-3 text-sm text-slate-700" role="status">No information was found in the configured trusted source.</p>}
      {!loading && !error && information?.status === 'found' && <>
        <dl className="mt-3 grid gap-3 sm:grid-cols-2">
          <div><dt className="text-xs font-semibold text-slate-600">Generic name</dt><dd className="text-sm text-slate-900">{information.generic_name}</dd></div>
          <div><dt className="text-xs font-semibold text-slate-600">Common brand names in catalogue</dt><dd className="text-sm text-slate-900">{information.brand_names.length ? information.brand_names.join(', ') : 'Not provided'}</dd></div>
          {information.dosage_form && <div><dt className="text-xs font-semibold text-slate-600">Catalogue dosage form</dt><dd className="text-sm text-slate-900">{information.dosage_form}</dd></div>}
          {information.route && <div><dt className="text-xs font-semibold text-slate-600">Catalogue route</dt><dd className="text-sm text-slate-900">{information.route}</dd></div>}
          {informationFields.map(([field, label]) => <div className="sm:col-span-2" key={field}><dt className="text-xs font-semibold text-slate-600">{label}</dt><dd className="whitespace-pre-wrap text-sm text-slate-800">{information[field] || 'Not provided by this source.'}</dd></div>)}
        </dl>
        {information.source_name && information.source_reference && <p className="mt-3 border-t border-blue-100 pt-3 text-xs text-slate-600">Source: {information.source_name}{information.source_published_date ? ` · Published ${information.source_published_date}` : ''} · <a className="font-semibold text-blue-800 underline" href={information.source_reference} rel="noreferrer" target="_blank">View original information</a></p>}
      </>}
      <p className="mt-3 border-t border-blue-100 pt-3 text-xs text-slate-600">General information does not replace professional medical advice. Side effects and interactions depend on individual circumstances. Do not change a prescribed medicine or dose based on this panel.</p>
    </aside>
  );
}
