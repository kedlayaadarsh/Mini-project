import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { ApiError } from '../../services/api';
import { MedicineInformationPanel } from './MedicineInformationPanel';
import {
  isImageDocument,
  isPdfDocument,
  prescriptionProcessingService,
  type MedicineConfirmationResponse,
  type MedicineExtractionCandidate,
  type MedicineExtractionResponse,
  type PrescriptionOCRLanguage,
  type PrescriptionOCRMode,
  type PrescriptionOCRResponse,
} from './prescriptionProcessingService';
import type { PrescriptionDocument } from './prescriptionService';

type Props = { prescriptionId: string; document: PrescriptionDocument | undefined };
type EditableField = 'medicine_name' | 'strength' | 'dosage_form' | 'dosage' | 'frequency' | 'duration' | 'route' | 'additional_instructions';
type EditableCandidate = MedicineExtractionCandidate & { selected: boolean; medicineId: string | null; fieldSources: Partial<Record<EditableField, 'AI-extracted' | 'Catalogue-sourced' | 'Manually corrected'>> };
type ManualMedicine = {
  id: number;
  line_number: string;
  medicine_name: string;
  strength: string;
  dosage_form: string;
  dosage: string;
  frequency: string;
  duration: string;
  route: string;
  additional_instructions: string;
  selected: boolean;
};

const editableFields: EditableField[] = ['medicine_name', 'strength', 'dosage_form', 'dosage', 'frequency', 'duration', 'route', 'additional_instructions'];
const labels: Record<EditableField, string> = {
  medicine_name: 'Medicine name', strength: 'Strength', dosage_form: 'Dosage form', dosage: 'Dosage', frequency: 'Frequency',
  duration: 'Duration', route: 'Route', additional_instructions: 'Additional instructions',
};

function safeError(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

function asEditable(candidate: MedicineExtractionCandidate): EditableCandidate {
  const fieldSources: EditableCandidate['fieldSources'] = {};
  for (const field of editableFields) if (candidate[field]) fieldSources[field] = 'AI-extracted';
  return { ...candidate, selected: false, medicineId: null, fieldSources };
}

function newManualMedicine(id: number): ManualMedicine {
  return {
    id, line_number: '', medicine_name: '', strength: '', dosage_form: '', dosage: '', frequency: '',
    duration: '', route: '', additional_instructions: '', selected: false,
  };
}

export function PrescriptionProcessingPanel({ prescriptionId, document }: Props) {
  const [documentUrl, setDocumentUrl] = useState('');
  const [documentError, setDocumentError] = useState('');
  const [ocr, setOcr] = useState<PrescriptionOCRResponse | null>(null);
  const [ocrLoading, setOcrLoading] = useState(false);
  const [ocrError, setOcrError] = useState('');
  const [ocrMode, setOcrMode] = useState<PrescriptionOCRMode>('printed');
  const [ocrLanguage, setOcrLanguage] = useState<PrescriptionOCRLanguage>('eng+fra');
  const [extraction, setExtraction] = useState<MedicineExtractionResponse | null>(null);
  const [candidates, setCandidates] = useState<EditableCandidate[]>([]);
  const [manualEntries, setManualEntries] = useState<ManualMedicine[]>([]);
  const [extractionLoading, setExtractionLoading] = useState(false);
  const [extractionError, setExtractionError] = useState('');
  const [confirmationLoading, setConfirmationLoading] = useState(false);
  const [confirmationError, setConfirmationError] = useState('');
  const [confirmationResult, setConfirmationResult] = useState<MedicineConfirmationResponse | null>(null);
  const autoOcrDocumentId = useRef<string | null>(null);
  const ocrInFlight = useRef(false);
  const confirmationInFlight = useRef(false);
  const manualId = useRef(0);

  useEffect(() => {
    let active = true;
    let objectUrl = '';
    setDocumentUrl('');
    setDocumentError('');
    if (!document) return () => { active = false; };
    void prescriptionProcessingService.downloadOriginal(prescriptionId).then((blob) => {
      if (!active) return;
      objectUrl = URL.createObjectURL(blob);
      setDocumentUrl(objectUrl);
    }).catch((error: unknown) => {
      if (active) setDocumentError(safeError(error, 'Unable to load the original document preview.'));
    });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [document?.id, prescriptionId]);

  useEffect(() => {
    if (document?.processing_status !== 'processed') return;
    let active = true;
    void prescriptionProcessingService.getMedicineCandidates(prescriptionId).then((result) => {
      if (!active) return;
      setExtraction(result);
      setCandidates(result.candidates.map(asEditable));
    }).catch((error: unknown) => {
      if (active) setExtractionError(safeError(error, 'Unable to load existing medicine candidates.'));
    });
    return () => { active = false; };
  }, [document?.processing_status, prescriptionId]);

  const unsupportedOcr = Boolean(document && isPdfDocument(document.media_type));
  const imageDocument = Boolean(document && isImageDocument(document.media_type));
  const selectedCount = useMemo(
    () => candidates.filter((candidate) => candidate.selected).length + manualEntries.filter((entry) => entry.selected).length,
    [candidates, manualEntries],
  );

  const runOcr = useCallback(async () => {
    if (ocrInFlight.current) return;
    ocrInFlight.current = true;
    setOcrLoading(true);
    setOcrError('');
    setExtractionError('');
    try {
      const ocrResult = await prescriptionProcessingService.runOCR(prescriptionId, ocrMode, ocrLanguage);
      setOcr(ocrResult);
      if (ocrResult.processing_status !== 'processed' || !ocrResult.extracted_text.trim()) {
        setOcrError('OCR returned no readable text. Compare the original and enter the medicine details manually.');
      }

      // Ask extraction for its explicit ocr_unavailable/no_candidates state too.
      setExtractionLoading(true);
      try {
        const result = await prescriptionProcessingService.extractMedicines(prescriptionId);
        setExtraction(result);
        setCandidates(result.candidates.map(asEditable));
      } catch (error) {
        setExtractionError(safeError(error, 'Medicine candidates could not be extracted.'));
      } finally {
        setExtractionLoading(false);
      }
    } catch (error) {
      setOcrError(safeError(error, 'OCR could not process this document. You can still review it manually.'));
    } finally {
      ocrInFlight.current = false;
      setOcrLoading(false);
    }
  }, [ocrLanguage, ocrMode, prescriptionId]);

  useEffect(() => {
    if (
      !document ||
      !imageDocument ||
      document.processing_status !== 'uploaded' ||
      autoOcrDocumentId.current === document.id
    ) return;
    autoOcrDocumentId.current = document.id;
    void runOcr();
  }, [document, imageDocument, runOcr]);

  async function extract() {
    setExtractionLoading(true);
    setExtractionError('');
    setConfirmationError('');
    setConfirmationResult(null);
    try {
      const result = await prescriptionProcessingService.extractMedicines(prescriptionId);
      setExtraction(result);
      setCandidates(result.candidates.map(asEditable));
    } catch (error) {
      setExtractionError(safeError(error, 'Medicine candidates could not be extracted.'));
    } finally {
      setExtractionLoading(false);
    }
  }

  function updateCandidate(index: number, update: Partial<EditableCandidate>) {
    setCandidates((current) => current.map((candidate, candidateIndex) => {
      if (candidateIndex !== index) return candidate;
      const field = editableFields.find((name) => Object.prototype.hasOwnProperty.call(update, name));
      return { ...candidate, ...update, fieldSources: field ? { ...candidate.fieldSources, [field]: 'Manually corrected' } : candidate.fieldSources };
    }));
  }

  function updateManual(id: number, update: Partial<ManualMedicine>) {
    setManualEntries((current) => current.map((entry) => entry.id === id ? { ...entry, ...update } : entry));
  }

  function addManualEntry() {
    setConfirmationError('');
    setConfirmationResult(null);
    const id = manualId.current++;
    setManualEntries((current) => [...current, newManualMedicine(id)]);
  }

  async function confirmSelected() {
    if (confirmationInFlight.current || confirmationResult) return;
    const selectedCandidates = candidates.flatMap((candidate, index) => candidate.selected ? [{ candidate, index }] : []);
    const selectedManual = manualEntries.filter((entry) => entry.selected);
    if (!selectedCandidates.length && !selectedManual.length) {
      setConfirmationError('Select a medicine and explicitly confirm its details before saving.');
      return;
    }
    if (selectedCandidates.some(({ candidate }) => !candidate.medicine_name?.trim())) {
      setConfirmationError('Enter a medicine name for every selected candidate.');
      return;
    }
    if (selectedManual.some((entry) => !entry.medicine_name.trim() || !/^[1-9]\d*$/.test(entry.line_number))) {
      setConfirmationError('Each manual entry needs a medicine name and a positive source line number from the original document.');
      return;
    }

    const confirmations = [
      ...selectedCandidates.map(({ candidate, index }) => ({
        candidate_index: index,
        line_number: candidate.line_number,
        confirmed: true as const,
        manual_entry: false,
        medicine_name: candidate.medicine_name!.trim(),
        medicine_id: candidate.medicineId,
        dosage_form: candidate.dosage_form,
        strength: candidate.strength,
        dosage: candidate.dosage,
        frequency: candidate.frequency,
        duration: candidate.duration,
        route: candidate.route,
        additional_instructions: candidate.additional_instructions,
      })),
      ...selectedManual.map((entry) => ({
        candidate_index: candidates.length + entry.id,
        line_number: Number(entry.line_number),
        confirmed: true as const,
        manual_entry: true,
        medicine_name: entry.medicine_name.trim(),
        dosage_form: entry.dosage_form.trim() || null,
        strength: entry.strength.trim() || null,
        dosage: entry.dosage.trim() || null,
        frequency: entry.frequency.trim() || null,
        duration: entry.duration.trim() || null,
        route: entry.route.trim() || null,
        additional_instructions: entry.additional_instructions.trim() || null,
      })),
    ];

    confirmationInFlight.current = true;
    setConfirmationLoading(true);
    setConfirmationError('');
    try {
      setConfirmationResult(await prescriptionProcessingService.confirmMedicines(prescriptionId, confirmations));
    } catch (error) {
      setConfirmationError(safeError(error, 'Confirmed medicines could not be saved.'));
    } finally {
      confirmationInFlight.current = false;
      setConfirmationLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <section className="ui-panel p-5 shadow-sm sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-blue-700">Prescription workflow · Step 2 of 3</p>
            <h2 className="mt-1 text-lg font-semibold text-slate-950">Original document and OCR</h2>
            <p className="mt-1 text-sm text-slate-600">OCR output is AI-extracted text and has not been verified.</p>
          </div>
          {imageDocument && <div className="flex flex-wrap items-end gap-2">
            <label className="text-xs font-semibold text-slate-700">Document text
              <select aria-label="OCR recognition mode" className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" disabled={ocrLoading} onChange={(event) => setOcrMode(event.target.value as PrescriptionOCRMode)} value={ocrMode}>
                <option value="printed">Printed · Tesseract</option>
                <option value="handwritten">Handwritten · TrOCR</option>
              </select>
            </label>
            <label className="text-xs font-semibold text-slate-700">OCR language
              <select aria-label="OCR language" className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" disabled={ocrLoading || ocrMode === 'handwritten'} onChange={(event) => setOcrLanguage(event.target.value as PrescriptionOCRLanguage)} value={ocrLanguage}>
                <option value="eng+fra">English + French</option>
                <option value="eng">English</option>
                <option value="fra">French</option>
              </select>
            </label>
            <button className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-60" disabled={ocrLoading} onClick={() => void runOcr()} type="button">{ocrLoading ? 'Processing…' : 'Run OCR'}</button>
          </div>}
        </div>
        {unsupportedOcr && <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-900">PDF preview is available below, but the backend does not support OCR processing for PDF uploads. You can still enter details manually after reviewing the original.</p>}
        {document && !imageDocument && !unsupportedOcr && <p className="mt-4 text-sm text-slate-600">OCR is not available for this document type.</p>}
        {documentError && <p className="mt-4 text-sm text-amber-800" role="status">{documentError}</p>}
        {documentUrl && document && imageDocument && <img alt="Original prescription document" className="mt-5 max-h-[32rem] w-full rounded-lg border border-slate-200 bg-slate-50 object-contain" src={documentUrl} />}
        {documentUrl && document && isPdfDocument(document.media_type) && <iframe className="mt-5 h-[32rem] w-full rounded-lg border border-slate-200" src={documentUrl} title="Original prescription PDF" />}
        {ocrError && <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-900" role="status">{ocrError}</p>}
        {ocr && <div className="mt-5 rounded-lg border border-blue-100 bg-blue-50/50 p-4"><div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold text-slate-900">Extracted text</h3><span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-semibold text-amber-900">AI-extracted · unverified</span><span className="text-xs text-slate-600">Status: {ocr.processing_status}</span>{ocr.segmentation_status === 'full_page_fallback' && <span className="text-xs text-amber-800">Line detection fallback used; review line breaks manually.</span>}</div><pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words font-sans text-sm leading-6 text-slate-800">{ocr.extracted_text || 'No readable text was returned. Use the original document to enter details manually.'}</pre></div>}
      </section>

      <section className="ui-panel p-5 shadow-sm sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div><p className="text-sm font-semibold text-blue-700">Step 3 of 3</p><h2 className="mt-1 text-lg font-semibold text-slate-950">Review and confirm medicines</h2><p className="mt-1 max-w-2xl text-sm text-slate-600">Compare every field with the original. AI candidates and catalogue matches are suggestions only. Nothing is saved as verified until you select and confirm it.</p></div>
          <div className="flex flex-wrap gap-2">
            <button className="rounded-lg border border-blue-200 bg-white px-4 py-2 text-sm font-semibold text-blue-800 hover:bg-blue-50 disabled:opacity-60" disabled={extractionLoading || ocrLoading || unsupportedOcr || (!ocr?.extracted_text && document?.processing_status !== 'processed')} onClick={() => void extract()} type="button">{extractionLoading ? 'Extracting…' : extraction ? 'Refresh candidates' : 'Extract candidates'}</button>
            <button className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-60" disabled={confirmationLoading || Boolean(confirmationResult)} onClick={addManualEntry} type="button">Add medicine manually</button>
          </div>
        </div>
        {unsupportedOcr && <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-900">PDF OCR is unsupported. Review the document above and enter medicine information manually.</p>}
        {extractionError && <p className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800" role="alert">{extractionError}</p>}
        {extraction && <div className="mt-5 space-y-4"><div className="flex flex-wrap items-center gap-2"><span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">Extraction status: {extraction.extraction_status.replace(/_/g, ' ')}</span><span className="text-xs text-slate-500">{extraction.review_notice}</span></div>
          {candidates.length === 0 && <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">No medicine candidates were returned. Review the original and use “Add medicine manually” to continue.</p>}
          {candidates.map((candidate, index) => <article className="rounded-xl border border-slate-200 p-4 sm:p-5" key={`${index}-${candidate.source_text}`}>
            <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Candidate {index + 1} · source line {candidate.line_number}</p><p className="mt-1 text-sm text-slate-700">Source: “{candidate.source_text}”</p></div><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${candidate.review_required ? 'bg-amber-100 text-amber-900' : 'bg-slate-100 text-slate-700'}`}>{candidate.review_required ? 'Review required' : candidate.candidate_status.replace(/_/g, ' ')}</span></div>
            {candidate.uncertain_fields.length > 0 && <p className="mt-3 text-xs text-amber-800">Uncertain fields: {candidate.uncertain_fields.join(', ')}</p>}
            <div className="mt-4 grid gap-3 sm:grid-cols-2">{editableFields.map((field) => <label className={field === 'additional_instructions' ? 'sm:col-span-2' : ''} key={field}><span className="text-xs font-semibold text-slate-700">{labels[field]}{candidate.uncertain_fields.includes(field) && <span className="ml-1 font-normal text-amber-800">· check</span>}</span><input aria-label={`${labels[field]} candidate ${index + 1}`} className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100" onChange={(event) => updateCandidate(index, { [field]: event.target.value || null })} value={candidate[field] ?? ''} /><span className="mt-1 block text-[11px] text-slate-500">{candidate.fieldSources[field] ?? 'Blank · no source value'}</span></label>)}</div>
            {candidate.medicine_match.candidates.length > 0 && <div className="mt-4 rounded-lg bg-slate-50 p-3"><p className="text-xs font-semibold text-slate-700">Possible catalogue matches · not verified</p><p className="mt-1 text-xs text-slate-500">Suggested by catalogue name similarity. Similarity is a text comparison only, not medical confidence. Select a match to load its sourced general information.</p><div className="mt-2 space-y-2">{candidate.medicine_match.candidates.map((match) => <label className="flex items-center gap-2 text-sm text-slate-800" key={match.medicine_id}><input checked={candidate.medicineId === match.medicine_id} name={`match-${index}`} onChange={() => {
              if (candidate.medicineId === match.medicine_id) {
                updateCandidate(index, { medicineId: null });
                return;
              }
              const update: Partial<EditableCandidate> = { medicineId: match.medicine_id, medicine_name: match.canonical_name };
              const catalogueFields = ['strength', 'dosage_form', 'route'] as const;
              for (const field of catalogueFields) {
                if (!candidate[field] && match[field]) Object.assign(update, { [field]: match[field] });
              }
              const fieldSources = { ...candidate.fieldSources, medicine_name: 'Catalogue-sourced' as const };
              for (const field of catalogueFields) {
                if (!candidate[field] && match[field]) fieldSources[field] = 'Catalogue-sourced';
              }
              setCandidates((current) => current.map((item, itemIndex) => itemIndex === index ? {
                ...item,
                ...update,
                fieldSources,
              } : item));
            }} type="checkbox" /><span>{match.canonical_name}{match.brand_name ? ` · ${match.brand_name}` : ''} <span className="text-xs text-slate-500">({match.similarity_score}/100 text similarity)</span></span></label>)}</div></div>}
            {candidate.medicineId && <MedicineInformationPanel medicineId={candidate.medicineId} prescriptionId={prescriptionId} />}
            <label className="mt-4 flex items-start gap-2 border-t border-slate-100 pt-4 text-sm text-slate-800"><input checked={candidate.selected} className="mt-0.5 accent-blue-700" onChange={(event) => updateCandidate(index, { selected: event.target.checked })} type="checkbox" /><span><span className="font-semibold">I reviewed this candidate and confirm these details</span><span className="mt-0.5 block text-xs text-slate-500">Verify against the original prescription before saving.</span></span></label>
          </article>)}
        </div>}

        {manualEntries.map((entry, index) => <article className="mt-4 rounded-xl border border-blue-200 bg-blue-50/30 p-4 sm:p-5" key={entry.id}>
          <div className="flex items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-blue-800">Manual entry {index + 1} · user-entered</p><p className="mt-1 text-sm text-slate-600">Enter only what you can read on the original. Leave unclear details blank.</p></div><button className="text-sm font-semibold text-slate-600 underline hover:text-slate-900" disabled={confirmationLoading || Boolean(confirmationResult)} onClick={() => setManualEntries((current) => current.filter((item) => item.id !== entry.id))} type="button">Remove</button></div>
          <label className="mt-4 block"><span className="text-xs font-semibold text-slate-700">Source line number on original document</span><input aria-label="Source line number" className="mt-1.5 w-full max-w-xs rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100" inputMode="numeric" min="1" onChange={(event) => updateManual(entry.id, { line_number: event.target.value })} type="number" value={entry.line_number} /></label>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">{editableFields.map((field) => <label className={field === 'additional_instructions' ? 'sm:col-span-2' : ''} key={field}><span className="text-xs font-semibold text-slate-700">{labels[field]}{field === 'medicine_name' && <span className="ml-1 text-red-700">· required</span>}</span><input className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100" onChange={(event) => updateManual(entry.id, { [field]: event.target.value })} required={field === 'medicine_name'} value={entry[field]} /></label>)}</div>
          <label className="mt-4 flex items-start gap-2 border-t border-blue-100 pt-4 text-sm text-slate-800"><input checked={entry.selected} className="mt-0.5 accent-blue-700" onChange={(event) => updateManual(entry.id, { selected: event.target.checked })} type="checkbox" /><span><span className="font-semibold">I entered and verified these details against the original</span><span className="mt-0.5 block text-xs text-slate-500">This explicit confirmation is required before saving.</span></span></label>
        </article>)}

        {confirmationError && <p className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800" role="alert">{confirmationError}</p>}
        {selectedCount > 0 && <div className="mt-5 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between"><p className="text-sm text-slate-600">{selectedCount} medicine{selectedCount === 1 ? '' : 's'} selected for confirmation.</p><button className="rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50" disabled={confirmationLoading || Boolean(confirmationResult)} onClick={() => void confirmSelected()} type="button">{confirmationLoading ? 'Saving…' : confirmationResult ? 'Confirmation saved' : 'Confirm selected medicines'}</button></div>}
        {confirmationResult && <div aria-live="polite" className="mt-4 rounded-lg border border-green-200 bg-green-50 p-4" role="status"><h3 className="font-semibold text-green-950">Confirmed medicines saved</h3><p className="mt-1 text-sm text-green-900">Only the medicines you explicitly confirmed were saved. Verify all fields against the original prescription.</p><ul className="mt-3 space-y-2">{confirmationResult.medicines.map((medicine) => <li className="rounded-md bg-white/80 px-3 py-2 text-sm text-slate-800" key={medicine.id}><span className="font-semibold">{medicine.verified_medicine_name}</span>{medicine.verified_strength && ` · ${medicine.verified_strength}`}<span className="ml-2 text-xs text-green-800">{medicine.verification_status}</span></li>)}</ul></div>}
      </section>
    </div>
  );
}
