import { useCallback, useEffect, useState } from 'react';
import { Activity, FileText, Search } from 'lucide-react';
import { Link } from 'react-router-dom';
import { ApiError } from '../../services/api';
import { WorkspaceStatus } from './WorkspaceStatus';
import { workspaceService, type HealthRecord } from './workspaceService';

const recordTypes = ['prescription', 'medicine', 'reminder', 'reminder_action', 'appointment', 'document', 'healthcare_record'];

export function HealthRecordsPage() {
  const [items, setItems] = useState<HealthRecord[]>([]);
  const [q, setQ] = useState('');
  const [type, setType] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setItems(await workspaceService.healthRecords({ q: q || undefined, record_type: type || undefined, date_from: from || undefined, date_to: to || undefined, limit: 50, offset })); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to load health records.'); }
    finally { setLoading(false); }
  }, [from, offset, q, to, type]);
  useEffect(() => { void load(); }, [load]);

  return <div className="space-y-5"><section><h2 className="text-xl font-semibold text-slate-950">Health records</h2><p className="mt-1 text-sm text-slate-600">A timeline assembled from your actual prescriptions, confirmed medicines, reminders, appointments, documents and healthcare records.</p></section>
    <section className="grid gap-2 ui-panel p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-4"><label className="flex items-center rounded-lg border px-2"><Search className="h-4 w-4 text-slate-400" /><input aria-label="Search records" className="min-w-0 p-2 text-sm outline-none" onChange={(e) => { setOffset(0); setQ(e.target.value); }} placeholder="Search records" value={q} /></label><select aria-label="Record category" className="rounded-lg border px-2 text-sm" onChange={(e) => { setOffset(0); setType(e.target.value); }} value={type}><option value="">All record types</option>{recordTypes.map((item) => <option key={item} value={item}>{item.replace(/_/g, ' ')}</option>)}</select><label className="text-xs text-slate-500">From<input aria-label="Date from" className="mt-1 block w-full rounded-lg border p-2 text-sm" onChange={(e) => { setOffset(0); setFrom(e.target.value); }} type="date" value={from} /></label><label className="text-xs text-slate-500">To<input aria-label="Date to" className="mt-1 block w-full rounded-lg border p-2 text-sm" onChange={(e) => { setOffset(0); setTo(e.target.value); }} type="date" value={to} /></label></section>
    {error && <WorkspaceStatus tone="error">{error} <button className="ml-2 underline" onClick={() => void load()} type="button">Retry</button></WorkspaceStatus>}
    <section className="ui-panel p-5 shadow-sm">{loading ? <p className="py-8 text-center text-sm text-slate-500">Loading timeline…</p> : items.length ? <ol className="relative ml-3 border-l border-blue-100">{items.map((item) => <li className="relative pb-6 pl-6 last:pb-0" key={`${item.record_type}-${item.id}`}><span className="absolute -left-[9px] top-1 grid h-4 w-4 place-items-center rounded-full border-2 border-white bg-blue-600 ring-1 ring-blue-200"><Activity className="h-2 w-2 text-white" /></span><article className="rounded-lg border border-slate-200 p-4"><div className="flex flex-wrap items-start justify-between gap-2"><div><p className="text-xs font-semibold uppercase tracking-wide text-blue-700">{item.record_type.replace(/_/g, ' ')}</p><h3 className="mt-1 font-semibold text-slate-950">{item.title}</h3>{item.summary && <p className="mt-1 text-sm text-slate-600">{item.summary}</p>}</div><time className="text-xs text-slate-500">{new Date(item.occurred_at).toLocaleString()}</time></div>{item.href && <Link className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-blue-700" to={item.href}><FileText className="h-3.5 w-3.5" />Open record</Link>}</article></li>)}</ol> : <p className="py-10 text-center text-sm text-slate-500">No health records match these filters.</p>}<div className="mt-4 flex justify-between border-t pt-3"><button className="rounded border px-3 py-1.5 text-xs disabled:opacity-40" disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - 50))} type="button">Previous</button><button className="rounded border px-3 py-1.5 text-xs disabled:opacity-40" disabled={items.length < 50 || loading} onClick={() => setOffset(offset + 50)} type="button">Load more</button></div></section>
  </div>;
}
