import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { CalendarDays, Pencil, Search, Trash2 } from 'lucide-react';
import { ApiError } from '../../services/api';
import { WorkspaceStatus } from './WorkspaceStatus';
import { workspaceService, type Appointment } from './workspaceService';

const blankForm = { facility_name: '', doctor_name: '', appointment_date: '', appointment_time: '', address: '', visit_purpose: '', notes: '', reminder_enabled: false };

export function AppointmentsPage() {
  const [items, setItems] = useState<Appointment[]>([]);
  const [period, setPeriod] = useState<'all' | 'upcoming' | 'past'>('upcoming');
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [form, setForm] = useState(blankForm);
  const [editId, setEditId] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setItems(await workspaceService.appointments(period, { q: query || undefined, status: statusFilter || undefined, date_from: dateFrom || undefined, date_to: dateTo || undefined })); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to load appointments.'); }
    finally { setLoading(false); }
  }, [dateFrom, dateTo, period, query, statusFilter]);
  useEffect(() => { void load(); }, [load]);

  function beginEdit(item: Appointment) {
    setEditId(item.id);
    setForm({ facility_name: item.facility_name, doctor_name: item.doctor_name ?? '', appointment_date: item.appointment_date, appointment_time: item.appointment_time.slice(0, 5), address: item.address ?? '', visit_purpose: item.visit_purpose ?? '', notes: item.notes ?? '', reminder_enabled: item.reminder_enabled });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setSuccess('');
    const payload = { ...form, doctor_name: form.doctor_name || null, address: form.address || null, visit_purpose: form.visit_purpose || null, notes: form.notes || null };
    try {
      if (editId) await workspaceService.updateAppointment(editId, payload);
      else await workspaceService.createAppointment(payload);
      setForm(blankForm); setEditId(''); setSuccess(editId ? 'Appointment updated.' : 'Appointment created.'); await load();
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to save appointment.'); }
    finally { setBusy(false); }
  }

  async function perform(item: Appointment, operation: 'cancel' | 'delete') {
    if (!window.confirm(operation === 'cancel' ? 'Cancel this appointment?' : 'Delete this appointment permanently?')) return;
    setBusy(true); setError(''); setSuccess('');
    try {
      if (operation === 'cancel') await workspaceService.cancelAppointment(item.id);
      else await workspaceService.deleteAppointment(item.id);
      setSuccess(operation === 'cancel' ? 'Appointment cancelled.' : 'Appointment deleted.'); await load();
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Appointment action failed.'); }
    finally { setBusy(false); }
  }

  return <div className="space-y-6">
    <section><h2 className="text-xl font-semibold text-slate-950">Appointments</h2><p className="mt-1 text-sm text-slate-600">Manage appointments associated with your account.</p></section>
    {error && <WorkspaceStatus tone="error">{error}</WorkspaceStatus>}{success && <WorkspaceStatus tone="success">{success}</WorkspaceStatus>}
    <form className="grid gap-3 ui-panel p-5 shadow-sm md:grid-cols-2" onSubmit={submit}>
      <div className="md:col-span-2"><h3 className="font-semibold">{editId ? 'Edit appointment' : 'Add an appointment'}</h3></div>
      <label className="text-sm font-medium">Hospital or clinic<input className="mt-1 block w-full rounded-lg border p-2.5" maxLength={250} onChange={(e) => setForm({ ...form, facility_name: e.target.value })} required value={form.facility_name} /></label>
      <label className="text-sm font-medium">Doctor name (optional)<input className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setForm({ ...form, doctor_name: e.target.value })} value={form.doctor_name} /></label>
      <label className="text-sm font-medium">Date<input className="mt-1 block w-full rounded-lg border p-2.5" min={new Date().toISOString().slice(0, 10)} onChange={(e) => setForm({ ...form, appointment_date: e.target.value })} required type="date" value={form.appointment_date} /></label>
      <label className="text-sm font-medium">Time<input className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setForm({ ...form, appointment_time: e.target.value })} required type="time" value={form.appointment_time} /></label>
      <label className="text-sm font-medium">Address<input className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setForm({ ...form, address: e.target.value })} value={form.address} /></label>
      <label className="text-sm font-medium">Visit purpose<input className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setForm({ ...form, visit_purpose: e.target.value })} value={form.visit_purpose} /></label>
      <label className="text-sm font-medium md:col-span-2">Notes<textarea className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setForm({ ...form, notes: e.target.value })} rows={2} value={form.notes} /></label>
      <label className="flex items-center gap-2 text-sm md:col-span-2"><input checked={form.reminder_enabled} onChange={(e) => setForm({ ...form, reminder_enabled: e.target.checked })} type="checkbox" />Reminder preference (saved with appointment; browser notifications are not scheduled in background)</label>
      <div className="flex gap-2 md:col-span-2"><button className="min-h-10 rounded-lg bg-blue-700 px-4 text-sm font-semibold text-white disabled:opacity-50" disabled={busy} type="submit">{busy ? 'Saving…' : editId ? 'Save changes' : 'Create appointment'}</button>{editId && <button className="px-3 text-sm text-slate-600" onClick={() => { setEditId(''); setForm(blankForm); }} type="button">Cancel edit</button>}</div>
    </form>
    <section className="ui-panel p-5 shadow-sm">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"><h3 className="font-semibold">Your appointments</h3><div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5"><div className="flex items-center rounded-lg border px-2"><Search className="h-4 w-4 text-slate-400" /><input aria-label="Search appointments" className="w-40 p-2 text-sm outline-none" onChange={(e) => setQuery(e.target.value)} placeholder="Search" value={query} /></div><select aria-label="Appointment period" className="rounded-lg border px-2 text-sm" onChange={(e) => setPeriod(e.target.value as typeof period)} value={period}><option value="upcoming">Upcoming</option><option value="past">Past</option><option value="all">All</option></select><select aria-label="Filter status" className="rounded-lg border px-2 text-sm" onChange={(e) => setStatusFilter(e.target.value)} value={statusFilter}><option value="">Any status</option><option value="scheduled">Scheduled</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option></select><input aria-label="Appointments from date" className="rounded-lg border px-2 text-sm" onChange={(e) => setDateFrom(e.target.value)} type="date" value={dateFrom} /><input aria-label="Appointments through date" className="rounded-lg border px-2 text-sm" onChange={(e) => setDateTo(e.target.value)} type="date" value={dateTo} /></div></div>
      {loading ? <p className="py-8 text-center text-sm text-slate-500">Loading appointments…</p> : items.length ? <div className="mt-4 grid gap-3 lg:grid-cols-2">{items.map((item) => <article className="rounded-xl border border-slate-200 p-4" key={item.id}><div className="flex justify-between gap-3"><div><p className="font-semibold text-slate-900">{item.facility_name}</p><p className="mt-1 flex items-center gap-1 text-sm text-blue-700"><CalendarDays className="h-4 w-4" />{new Date(`${item.appointment_date}T${item.appointment_time}`).toLocaleString()}</p>{item.doctor_name && <p className="mt-2 text-sm text-slate-700">Dr. {item.doctor_name}</p>}{item.address && <p className="mt-1 text-xs text-slate-500">{item.address}</p>}{item.visit_purpose && <p className="mt-2 text-sm text-slate-600">{item.visit_purpose}</p>}</div><span className="h-fit rounded-full bg-slate-100 px-2.5 py-1 text-xs">{item.status}</span></div><div className="mt-3 flex gap-2"><button className="inline-flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs" onClick={() => beginEdit(item)} type="button"><Pencil className="h-3 w-3" />Edit</button>{item.status === 'scheduled' && <button className="rounded-md border px-2 py-1.5 text-xs" onClick={() => void perform(item, 'cancel')} type="button">Cancel</button>}<button className="inline-flex items-center gap-1 rounded-md border border-red-200 px-2 py-1.5 text-xs text-red-700" onClick={() => void perform(item, 'delete')} type="button"><Trash2 className="h-3 w-3" />Delete</button></div></article>)}</div> : <p className="py-8 text-center text-sm text-slate-500">No appointments in this view.</p>}
    </section>
  </div>;
}
