import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Bell, Check, Clock3, Pencil, Pause, Play, SkipForward, Trash2 } from 'lucide-react';
import { ApiError } from '../../services/api';
import { WorkspaceStatus } from './WorkspaceStatus';
import { workspaceService, type ConfirmedMedicineOption, type Reminder, type ReminderLog } from './workspaceService';

const today = () => new Date().toISOString().slice(0, 10);
const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

export function RemindersPage() {
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [todayItems, setTodayItems] = useState<Reminder[]>([]);
  const [medicines, setMedicines] = useState<ConfirmedMedicineOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busyId, setBusyId] = useState('');
  const [editId, setEditId] = useState('');
  const [history, setHistory] = useState<ReminderLog[] | null>(null);
  const [pendingSchedule, setPendingSchedule] = useState<{ medicineId: string; medicineName: string; payload: Record<string, unknown>; editId: string } | null>(null);
  const [savingSchedule, setSavingSchedule] = useState(false);
  const [permission, setPermission] = useState(() => typeof Notification === 'undefined' ? 'unsupported' : Notification.permission);
  const formRef = useRef<HTMLFormElement>(null);
  const editing = reminders.find((item) => item.id === editId);

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const [all, todayRows, options] = await Promise.all([workspaceService.reminders(), workspaceService.todayReminders(), workspaceService.eligibleMedicines()]);
      setReminders(all); setTodayItems(todayRows); setMedicines(options);
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to load reminders.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (permission !== 'granted') return;
    const notifyDue = () => {
      const now = Date.now();
      reminders.filter((item) => item.status === 'active' && item.next_trigger_at && new Date(item.next_trigger_at).getTime() <= now).forEach((item) => {
        const occurrence = item.next_trigger_at as string;
        const key = `medi-ai-reminder:${item.id}:${occurrence}`;
        if (sessionStorage.getItem(key)) return;
        sessionStorage.setItem(key, 'shown');
        new Notification('Medi AI medicine reminder', { body: item.title, tag: key });
      });
    };
    notifyDue(); const timer = window.setInterval(notifyDue, 30_000);
    return () => window.clearInterval(timer);
  }, [permission, reminders]);

  async function enableNotifications() {
    if (typeof Notification === 'undefined') { setPermission('unsupported'); return; }
    setPermission(await Notification.requestPermission());
  }

  function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setMessage('');
    const form = event.currentTarget;
    const data = new FormData(form);
    const medicineId = String(data.get('medicine'));
    const selected = medicines.find((item) => item.prescription_medicine_id === medicineId) ?? medicines.find((item) => item.prescription_medicine_id === editing?.prescription_medicine_id);
    if (!selected) { setError('Choose a confirmed medicine.'); return; }
    const times = String(data.get('times')).split(',').map((value) => value.trim()).filter(Boolean);
    const days = data.getAll('days').map(Number);
    const payload: Record<string, unknown> = {
      title: String(data.get('title') || selected.medicine_name),
      notes: String(data.get('notes') || '') || null,
      frequency: String(data.get('frequency')),
      times, days_of_week: days,
      timezone: zone, starts_on: String(data.get('starts_on')),
      ends_on: String(data.get('ends_on') || '') || null,
    };
    setPendingSchedule({ medicineId, medicineName: selected.medicine_name, payload, editId });
  }

  async function confirmSchedule() {
    if (!pendingSchedule || savingSchedule) return;
    setSavingSchedule(true); setError(''); setMessage('');
    try {
      if (pendingSchedule.editId) await workspaceService.updateReminder(pendingSchedule.editId, pendingSchedule.payload);
      else await workspaceService.createReminder({ ...pendingSchedule.payload, prescription_medicine_id: pendingSchedule.medicineId });
      setEditId(''); setPendingSchedule(null);
      setMessage(pendingSchedule.editId ? 'Reminder updated.' : 'Reminder saved.');
      formRef.current?.reset(); await load();
    } catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to save reminder.'); }
    finally { setSavingSchedule(false); }
  }

  async function action(id: string, callback: () => Promise<unknown>, success: string) {
    setBusyId(id); setError(''); setMessage('');
    try { await callback(); setMessage(success); await load(); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Reminder action failed.'); }
    finally { setBusyId(''); }
  }

  async function showHistory(id: string) {
    setBusyId(id); setError('');
    try { setHistory(await workspaceService.reminderHistory(id)); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to load reminder history.'); }
    finally { setBusyId(''); }
  }

  return <div className="space-y-6">
    <section className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-xl font-semibold text-slate-950">Medicine reminders</h2><p className="mt-1 text-sm text-slate-600">Schedules are created only from medicines you explicitly confirmed.</p></div><button className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700" onClick={() => void enableNotifications()} type="button"><Bell className="h-4 w-4" />{permission === 'granted' ? 'Browser notifications enabled' : 'Enable browser notifications'}</button></section>
    {permission === 'denied' && <p className="text-xs text-amber-800">Notifications are blocked by your browser. Reminders can still be viewed while Medi AI is open.</p>}
    {permission === 'unsupported' && <p className="text-xs text-amber-800">This browser does not support notifications.</p>}
    {error && <WorkspaceStatus tone="error">{error}</WorkspaceStatus>}{message && <WorkspaceStatus tone="success">{message}</WorkspaceStatus>}
    <div className="grid gap-5 xl:grid-cols-[minmax(19rem,0.8fr)_1.2fr]">
      <form ref={formRef} key={editId || 'new'} className="space-y-4 ui-panel p-5 shadow-sm" onSubmit={handleCreate}>
        <div><h3 className="font-semibold text-slate-950">{editId ? 'Edit reminder' : 'Create reminder'}</h3><p className="mt-1 text-xs text-slate-500">Check the full schedule before saving. Medi AI does not infer missing directions.</p></div>
        <label className="block text-sm font-medium text-slate-700">Confirmed medicine<select className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5" defaultValue={medicines.find((item) => item.medicine_name === editing?.medicine_name)?.prescription_medicine_id ?? ''} disabled={Boolean(editId)} name="medicine" required><option disabled value="">Choose a confirmed medicine</option>{medicines.map((item) => <option key={item.prescription_medicine_id} value={item.prescription_medicine_id}>{item.medicine_name}{item.strength ? ` · ${item.strength}` : ''}</option>)}</select></label>
        {!medicines.length && !loading && <p className="text-xs text-amber-800">No confirmed medicines are available. Review and confirm a medicine from a prescription first.</p>}
        <label className="block text-sm font-medium text-slate-700">Reminder title<input className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5" defaultValue={editing?.title ?? ''} name="title" placeholder="Uses the confirmed medicine name when blank" /></label>
        <div className="grid gap-3 sm:grid-cols-2"><label className="block text-sm font-medium text-slate-700">Frequency<select className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5" defaultValue={editing?.frequency ?? 'daily'} name="frequency"><option value="daily">Daily</option><option value="weekly">Weekly</option></select></label><label className="block text-sm font-medium text-slate-700">Time(s), comma separated<input className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5" defaultValue={editing?.times.join(', ') ?? '08:00'} name="times" placeholder="08:00, 20:00" required /></label></div>
        <fieldset className="rounded-lg border border-slate-200 p-3"><legend className="px-1 text-xs font-semibold text-slate-600">Weekly days (select only for weekly)</legend><div className="flex flex-wrap gap-x-3 gap-y-2">{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((label, index) => <label className="flex items-center gap-1 text-xs text-slate-700" key={label}><input defaultChecked={editing?.days_of_week.includes(index + 1)} name="days" type="checkbox" value={index + 1} />{label}</label>)}</div></fieldset>
        <div className="grid gap-3 sm:grid-cols-2"><label className="block text-sm font-medium text-slate-700">Starts<input className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5" defaultValue={editing?.starts_on ?? today()} name="starts_on" required type="date" /></label><label className="block text-sm font-medium text-slate-700">Ends (optional)<input className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5" defaultValue={editing?.ends_on ?? ''} name="ends_on" type="date" /></label></div>
        <label className="block text-sm font-medium text-slate-700">Notes (optional)<textarea className="mt-1 block w-full rounded-lg border border-slate-300 p-2.5" defaultValue={editing?.notes ?? ''} name="notes" rows={2} /></label>
        <p className="text-xs text-slate-500">Time zone: {zone}</p><button className="min-h-10 w-full rounded-lg bg-blue-700 px-4 text-sm font-semibold text-white disabled:opacity-50" disabled={loading || !medicines.length || Boolean(pendingSchedule)} type="submit">{editId ? 'Review schedule changes' : 'Review schedule'}</button>{editId && <button className="w-full text-sm text-slate-600" onClick={() => setEditId('')} type="button">Cancel edit</button>}
      </form>
      <section className="space-y-5">
        <article className="ui-panel p-5 shadow-sm"><h3 className="font-semibold text-slate-950">Today</h3>{loading ? <p className="mt-3 text-sm text-slate-500">Loading reminders…</p> : todayItems.length ? <div className="mt-3 space-y-2">{todayItems.map((item) => <ReminderCard key={item.id} item={item} busy={busyId === item.id} onAction={action} onEdit={() => setEditId(item.id)} onHistory={showHistory} />)}</div> : <p className="mt-3 text-sm text-slate-500">No reminders are scheduled for today.</p>}</article>
        <article className="ui-panel p-5 shadow-sm"><h3 className="font-semibold text-slate-950">All reminders</h3>{loading ? <p className="mt-3 text-sm text-slate-500">Loading…</p> : reminders.length ? <div className="mt-3 space-y-2">{reminders.map((item) => <ReminderCard key={item.id} item={item} busy={busyId === item.id} onAction={action} onEdit={() => setEditId(item.id)} onHistory={showHistory} />)}</div> : <p className="mt-3 text-sm text-slate-500">No reminders have been created.</p>}</article>
      </section>
    </div>
    {pendingSchedule && <div className="fixed inset-0 z-40 grid place-items-center bg-slate-950/40 p-4"><section aria-labelledby="reminder-review-title" aria-modal="true" className="w-full max-w-lg rounded-xl bg-white p-5 shadow-xl" role="dialog"><h3 className="text-lg font-semibold text-slate-950" id="reminder-review-title">Review reminder schedule</h3><p className="mt-1 text-sm text-slate-600">Confirm these details before saving. This schedule is user-entered and is not medical advice.</p><dl className="mt-4 grid grid-cols-[7rem_1fr] gap-x-3 gap-y-2 text-sm"><dt className="text-slate-500">Medicine</dt><dd className="font-medium">{pendingSchedule.medicineName}</dd><dt className="text-slate-500">Title</dt><dd>{String(pendingSchedule.payload.title)}</dd><dt className="text-slate-500">Frequency</dt><dd>{String(pendingSchedule.payload.frequency)}</dd><dt className="text-slate-500">Times</dt><dd>{(pendingSchedule.payload.times as string[]).join(', ')}</dd><dt className="text-slate-500">Weekly days</dt><dd>{(pendingSchedule.payload.days_of_week as number[]).length ? (pendingSchedule.payload.days_of_week as number[]).map((day) => ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][day - 1]).join(', ') : 'Not selected'}</dd><dt className="text-slate-500">Starts</dt><dd>{String(pendingSchedule.payload.starts_on)}</dd><dt className="text-slate-500">Ends</dt><dd>{String(pendingSchedule.payload.ends_on ?? 'No end date')}</dd><dt className="text-slate-500">Time zone</dt><dd>{String(pendingSchedule.payload.timezone)}</dd><dt className="text-slate-500">Notes</dt><dd>{String(pendingSchedule.payload.notes ?? 'None')}</dd></dl><div className="mt-5 flex justify-end gap-2"><button className="rounded-lg border border-slate-300 px-4 py-2 text-sm" disabled={savingSchedule} onClick={() => setPendingSchedule(null)} type="button">Edit schedule</button><button className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50" disabled={savingSchedule} onClick={() => void confirmSchedule()} type="button">{savingSchedule ? 'Saving…' : 'Confirm and save'}</button></div></section></div>}
    {history && <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/40 p-4"><section aria-label="Reminder history" className="max-h-[80vh] w-full max-w-lg overflow-auto rounded-xl bg-white p-5 shadow-xl"><div className="flex justify-between"><h3 className="font-semibold">Medication action history</h3><button onClick={() => setHistory(null)} type="button">Close</button></div>{history.length ? history.map((row) => <p className="border-b py-3 text-sm" key={row.id}>{row.medication_action} · {new Date(row.scheduled_for).toLocaleString()}{row.notes ? ` · ${row.notes}` : ''}</p>) : <p className="py-4 text-sm text-slate-500">No actions recorded. Notification delivery is not proof of medication use.</p>}</section></div>}
  </div>;
}

function ReminderCard({ item, busy, onAction, onEdit, onHistory }: { item: Reminder; busy: boolean; onAction: (id: string, callback: () => Promise<unknown>, success: string) => void; onEdit: () => void; onHistory: (id: string) => void }) {
  const due = !item.next_trigger_at || new Date(item.next_trigger_at).getTime() <= Date.now();
  return <article className="rounded-lg border border-slate-200 p-3"><div className="flex flex-wrap items-start justify-between gap-2"><div><p className="font-medium text-slate-900">{item.title}</p><p className="mt-1 text-xs text-slate-500">{item.frequency} · {item.times.join(', ')} · {item.status}</p>{item.next_trigger_at && <p className="mt-1 flex items-center gap-1 text-xs text-blue-700"><Clock3 className="h-3 w-3" />Next {new Date(item.next_trigger_at).toLocaleString()}</p>}</div><span className="text-xs text-slate-500">{item.medicine_name}</span></div><div className="mt-3 flex flex-wrap gap-2">{item.status === 'active' && <><button disabled={busy || !due} title={due ? "Record this medication action" : "Available at the scheduled reminder time"} className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-1 text-xs text-emerald-800" onClick={() => onAction(item.id, () => workspaceService.markReminder(item.id, 'taken', item.next_trigger_at ?? undefined), 'Taken action recorded.')}><Check className="h-3 w-3" />Taken</button><button disabled={busy || !due} title={due ? "Record this medication action" : "Available at the scheduled reminder time"} className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-2 py-1 text-xs text-amber-800" onClick={() => onAction(item.id, () => workspaceService.markReminder(item.id, 'skipped', item.next_trigger_at ?? undefined), 'Skipped action recorded.')}><SkipForward className="h-3 w-3" />Skipped</button><button disabled={busy} className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs" onClick={() => onAction(item.id, () => workspaceService.pauseReminder(item.id), 'Reminder paused.')}><Pause className="h-3 w-3" />Pause</button></>}{item.status === 'paused' && <button disabled={busy} className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs" onClick={() => onAction(item.id, () => workspaceService.resumeReminder(item.id), 'Reminder resumed.')}><Play className="h-3 w-3" />Resume</button>}<button className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs" onClick={onEdit}><Pencil className="h-3 w-3" />Edit</button><button className="rounded-md border px-2 py-1 text-xs" onClick={() => onHistory(item.id)}>History</button><button className="inline-flex items-center gap-1 rounded-md border border-red-200 px-2 py-1 text-xs text-red-700" onClick={() => window.confirm('Delete this reminder and its history?') && onAction(item.id, () => workspaceService.deleteReminder(item.id), 'Reminder deleted.')}><Trash2 className="h-3 w-3" />Delete</button></div></article>;
}
