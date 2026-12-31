import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Download, Eye, FilePlus2, Pencil, Search, Trash2, X } from 'lucide-react';
import { ApiError } from '../../services/api';
import { patientService, type PatientProfile } from '../prescriptions/patientService';
import { WorkspaceStatus } from './WorkspaceStatus';
import { workspaceService, type Appointment, type HealthcareDocument } from './workspaceService';

const maxBytes = 10 * 1024 * 1024;
const categories = ['lab_report', 'blood_report', 'scan_report', 'discharge_summary', 'consultation_document', 'bill', 'other'] as const;
const categoryLabel = (value: string) => value.replace(/_/g, ' ').replace(/\b\w/g, (letter: string) => letter.toUpperCase());

export function DocumentsPage() {
  const [documents, setDocuments] = useState<HealthcareDocument[]>([]);
  const [profiles, setProfiles] = useState<PatientProfile[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [profileId, setProfileId] = useState('');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [previewUrl, setPreviewUrl] = useState('');
  const [editing, setEditing] = useState('');
  const [metadata, setMetadata] = useState({ title: '', facility_name: '', visit_date: '', document_type: 'other' });

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const [docs, patients, visits] = await Promise.all([workspaceService.documents({ q: query || undefined, document_type: category || undefined, date_from: dateFrom || undefined, date_to: dateTo || undefined, limit: 100 }), patientService.list(), workspaceService.appointments('all')]);
      setDocuments(docs); setProfiles(patients); setAppointments(visits);
      const self = patients.find((item) => item.relationship_label?.toLowerCase() === 'self');
      setProfileId((current) => current || self?.id || patients[0]?.id || '');
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to load medical documents.'); }
    finally { setLoading(false); }
  }, [category, dateFrom, dateTo, query]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setSuccess('');
    if (!file) { setError('Choose a document to upload.'); return; }
    if (!profileId) { setError('Your patient profile is not available.'); return; }
    if (file.size > maxBytes) { setError('The maximum file size is 10 MiB.'); return; }
    if (!/\.(pdf|png|jpe?g|gif|webp)$/i.test(file.name)) { setError('Choose a PDF, PNG, JPEG, GIF or WebP file.'); return; }
    setBusy(true);
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await workspaceService.uploadDocument(file, { patient_profile_id: profileId, document_type: String(data.get('document_type')), title: String(data.get('title') || '') || undefined, facility_name: String(data.get('facility_name') || '') || undefined, visit_date: String(data.get('visit_date') || '') || undefined, appointment_id: String(data.get('appointment_id') || '') || undefined });
      setFile(null); form.reset(); setSuccess('Document uploaded to your private medical records.'); await load();
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Document upload failed.'); }
    finally { setBusy(false); }
  }

  async function preview(document: HealthcareDocument) {
    setError(''); setBusy(true);
    try {
      const blob = await workspaceService.documentBlob(document.id, true);
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to preview this document.'); }
    finally { setBusy(false); }
  }

  async function download(document: HealthcareDocument) {
    setError('');
    try { const blob = await workspaceService.documentBlob(document.id); const link = URL.createObjectURL(blob); const anchor = window.document.createElement('a'); anchor.href = link; anchor.download = document.original_filename; anchor.click(); URL.revokeObjectURL(link); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to download this document.'); }
  }

  async function saveMetadata(document: HealthcareDocument) {
    setBusy(true); setError('');
    try { await workspaceService.updateDocument(document.id, { title: metadata.title || null, facility_name: metadata.facility_name || null, visit_date: metadata.visit_date || null, document_type: metadata.document_type }); setEditing(''); setSuccess('Document details updated.'); await load(); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to update document details.'); }
    finally { setBusy(false); }
  }

  async function remove(document: HealthcareDocument) {
    if (!window.confirm(`Delete ${document.original_filename}?`)) return;
    setBusy(true); setError('');
    try { await workspaceService.deleteDocument(document.id); setSuccess('Document deleted.'); await load(); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to delete the document.'); }
    finally { setBusy(false); }
  }

  return <div className="space-y-6">
    <section><h2 className="text-xl font-semibold text-slate-950">Medical documents</h2><p className="mt-1 text-sm text-slate-600">Private files shared across your healthcare workspace.</p></section>
    {error && <WorkspaceStatus tone="error">{error}</WorkspaceStatus>}{success && <WorkspaceStatus tone="success">{success}</WorkspaceStatus>}
    <form className="grid gap-3 ui-panel p-5 shadow-sm md:grid-cols-2" onSubmit={upload}>
      <div className="flex items-center gap-2 md:col-span-2"><FilePlus2 className="h-5 w-5 text-blue-700" /><h3 className="font-semibold">Upload document</h3></div>
      <label className="text-sm font-medium">Patient profile<select className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setProfileId(e.target.value)} required value={profileId}>{profiles.map((item) => <option key={item.id} value={item.id}>{item.display_name}</option>)}</select></label>
      <label className="text-sm font-medium">Category<select className="mt-1 block w-full rounded-lg border p-2.5" name="document_type">{categories.map((item) => <option key={item} value={item}>{categoryLabel(item)}</option>)}</select></label>
      <label className="text-sm font-medium">Title (optional)<input className="mt-1 block w-full rounded-lg border p-2.5" maxLength={250} name="title" /></label>
      <label className="text-sm font-medium">Hospital or facility<input className="mt-1 block w-full rounded-lg border p-2.5" maxLength={250} name="facility_name" /></label>
      <label className="text-sm font-medium">Visit date<input className="mt-1 block w-full rounded-lg border p-2.5" name="visit_date" type="date" /></label>
      <label className="text-sm font-medium">Associate appointment (optional)<select className="mt-1 block w-full rounded-lg border p-2.5" name="appointment_id"><option value="">None</option>{appointments.map((item) => <option key={item.id} value={item.id}>{item.facility_name} · {item.appointment_date}</option>)}</select></label>
      <label className="text-sm font-medium md:col-span-2">File (PDF or supported image, max 10 MiB)<input accept=".pdf,.png,.jpg,.jpeg,.gif,.webp,application/pdf,image/png,image/jpeg,image/gif,image/webp" className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required type="file" />{file && <span className="mt-1 block text-xs text-slate-500">{file.name} · {(file.size / 1024 / 1024).toFixed(2)} MiB</span>}</label>
      <button className="min-h-10 rounded-lg bg-blue-700 px-4 text-sm font-semibold text-white disabled:opacity-50 md:col-span-2" disabled={busy || !profiles.length} type="submit">{busy ? 'Uploading…' : 'Upload securely'}</button>
    </form>
    <section className="ui-panel p-5 shadow-sm"><div className="flex flex-wrap items-center justify-between gap-3"><h3 className="font-semibold">Your documents</h3><div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4"><label className="flex items-center rounded-lg border px-2"><Search className="h-4 w-4 text-slate-400" /><input aria-label="Search documents" className="w-36 p-2 text-sm outline-none" onChange={(e) => setQuery(e.target.value)} placeholder="Search" value={query} /></label><select aria-label="Filter category" className="rounded-lg border px-2 text-sm" onChange={(e) => setCategory(e.target.value)} value={category}><option value="">All categories</option>{categories.map((item) => <option key={item} value={item}>{categoryLabel(item)}</option>)}</select><input aria-label="Documents from date" className="rounded-lg border px-2 text-sm" onChange={(e) => setDateFrom(e.target.value)} type="date" value={dateFrom} /><input aria-label="Documents through date" className="rounded-lg border px-2 text-sm" onChange={(e) => setDateTo(e.target.value)} type="date" value={dateTo} /></div></div>
      {loading ? <p className="py-8 text-center text-sm text-slate-500">Loading documents…</p> : documents.length ? <div className="mt-4 divide-y divide-slate-100">{documents.map((document) => <article className="py-4" key={document.id}><div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><h4 className="truncate font-medium text-slate-900">{document.title || document.original_filename}</h4><p className="mt-1 text-xs text-slate-500">{categoryLabel(document.document_type)} · {document.facility_name || 'Facility not provided'} · Uploaded {new Date(document.created_at).toLocaleDateString()} · {(document.byte_size / 1024 / 1024).toFixed(2)} MiB</p>{document.visit_date && <p className="mt-1 text-xs text-slate-500">Visit date: {document.visit_date}</p>}</div><div className="flex gap-2"><button aria-label={`Preview ${document.original_filename}`} className="rounded-lg border p-2" onClick={() => void preview(document)} type="button"><Eye className="h-4 w-4" /></button><button aria-label={`Download ${document.original_filename}`} className="rounded-lg border p-2" onClick={() => void download(document)} type="button"><Download className="h-4 w-4" /></button><button aria-label={`Edit ${document.original_filename}`} className="rounded-lg border p-2" onClick={() => { setEditing(document.id); setMetadata({ title: document.title ?? '', facility_name: document.facility_name ?? '', visit_date: document.visit_date ?? '', document_type: document.document_type }); }} type="button"><Pencil className="h-4 w-4" /></button><button aria-label={`Delete ${document.original_filename}`} className="rounded-lg border border-red-200 p-2 text-red-700" onClick={() => void remove(document)} type="button"><Trash2 className="h-4 w-4" /></button></div></div>{editing === document.id && <div className="mt-3 grid gap-2 rounded-lg bg-slate-50 p-3 sm:grid-cols-2"><input aria-label="Document title" className="rounded border p-2 text-sm" onChange={(e) => setMetadata({ ...metadata, title: e.target.value })} placeholder="Title" value={metadata.title} /><input aria-label="Facility name" className="rounded border p-2 text-sm" onChange={(e) => setMetadata({ ...metadata, facility_name: e.target.value })} placeholder="Facility" value={metadata.facility_name} /><input aria-label="Visit date" className="rounded border p-2 text-sm" onChange={(e) => setMetadata({ ...metadata, visit_date: e.target.value })} type="date" value={metadata.visit_date} /><select aria-label="Document category" className="rounded border p-2 text-sm" onChange={(e) => setMetadata({ ...metadata, document_type: e.target.value })} value={metadata.document_type}>{categories.map((item) => <option key={item} value={item}>{categoryLabel(item)}</option>)}</select><div className="flex gap-2"><button className="rounded bg-blue-700 px-3 py-2 text-xs font-semibold text-white" onClick={() => void saveMetadata(document)} type="button">Save</button><button className="rounded border px-3 py-2 text-xs" onClick={() => setEditing('')} type="button">Cancel</button></div></div>}</article>)}</div> : <p className="py-8 text-center text-sm text-slate-500">No matching documents yet.</p>}</section>
    {previewUrl && <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/60 p-3"><section aria-label="Document preview" className="flex h-[90vh] w-full max-w-5xl flex-col rounded-xl bg-white p-3"><div className="flex justify-between pb-2"><h3 className="font-semibold">Private document preview</h3><button aria-label="Close preview" onClick={() => { URL.revokeObjectURL(previewUrl); setPreviewUrl(''); }} type="button"><X className="h-5 w-5" /></button></div><iframe className="min-h-0 flex-1 rounded border" src={previewUrl} title="Healthcare document preview" /></section></div>}
  </div>;
}
