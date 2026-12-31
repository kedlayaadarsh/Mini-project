import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Activity, ArrowUpRight, Bell, CalendarDays, FileText, FolderClosed, HeartPulse, MapPin, Plus, Search, Upload, UserRound, type LucideIcon } from 'lucide-react';
import { Link } from 'react-router-dom';

import { useAuth } from '../features/auth/AuthContext';
import { ApiError } from '../services/api';
import { WorkspaceStatus } from '../features/workspace/WorkspaceStatus';
import { workspaceService, type DashboardSummary, type NearbyFacility } from '../features/workspace/workspaceService';

function StatCard({ icon: Icon, label, value, detail, to, loading = false }: { icon: LucideIcon; label: string; value: number | string; detail: string; to?: string; loading?: boolean }) {
  const content = <><div className="flex items-start justify-between gap-3"><div className="grid h-10 w-10 place-items-center rounded-xl bg-blue-50 text-blue-700"><Icon className="h-[19px] w-[19px]" /></div>{to && <ArrowUpRight className="h-4 w-4 text-slate-400" />}</div><p className="mt-5 text-sm font-medium text-slate-600">{label}</p>{loading ? <div aria-label={`Loading ${label.toLowerCase()}`} className="mt-2 h-8 w-20 animate-pulse rounded bg-slate-100" role="status" /> : <p className="mt-1 text-2xl font-semibold text-slate-950">{value}</p>}<p className="mt-2 text-xs text-slate-500">{detail}</p></>;
  return to ? <Link className="ui-panel block p-4 transition-colors hover:border-blue-200 sm:p-5" to={to}>{content}</Link> : <article className="ui-panel p-4 sm:p-5">{content}</article>;
}

export function DashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [nearbyQuery, setNearbyQuery] = useState('');
  const [nearby, setNearby] = useState<NearbyFacility[]>([]);
  const [nearbyLoading, setNearbyLoading] = useState(false);
  const [nearbyError, setNearbyError] = useState('');
  const [nearbyArea, setNearbyArea] = useState('');

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setData(await workspaceService.dashboard()); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to load your dashboard.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function searchNearby(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!nearbyQuery.trim() || nearbyLoading) return;
    setNearbyLoading(true); setNearbyError('');
    try {
      const resolved = await workspaceService.resolveNearbyLocation(nearbyQuery.trim());
      const found = await workspaceService.nearby('hospitals', 'hospital', { latitude: resolved.latitude, longitude: resolved.longitude });
      setNearby(found);
      setNearbyArea(resolved.formatted_address);
    }
    catch (cause) { setNearbyError(cause instanceof ApiError && cause.status === 404 ? 'No matching city or area was found.' : 'Healthcare search is temporarily unavailable. Please try again.'); setNearby([]); setNearbyArea(''); }
    finally { setNearbyLoading(false); }
  }

  const displayName = user?.display_name?.trim() || user?.email?.split('@')[0] || 'there';
  const today = new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(new Date());
  return <div className="space-y-7 sm:space-y-8">
    <section className="relative overflow-hidden rounded-2xl border border-blue-100 bg-white p-5 shadow-sm sm:p-7 lg:p-8"><div aria-hidden="true" className="absolute -right-12 -top-20 h-64 w-64 rounded-full bg-blue-50" /><div className="relative flex flex-col justify-between gap-6 sm:flex-row sm:items-center"><div><p className="text-xs font-semibold uppercase tracking-[0.12em] text-blue-700">{today}</p><h2 className="mt-2 text-2xl font-semibold tracking-tight text-slate-950 sm:text-[28px]">Welcome back, {displayName}</h2><p className="mt-2 max-w-xl text-sm leading-6 text-slate-600">Here is an overview of your healthcare activity.</p></div><Link className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white" to="/prescriptions/new"><Upload className="h-4 w-4" />Upload prescription</Link></div></section>
    {error && <WorkspaceStatus tone="error">{error} <button className="ml-2 underline" onClick={() => void load()} type="button">Try again</button></WorkspaceStatus>}
    <section aria-label="Healthcare overview" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4 sm:gap-4"><StatCard detail="All owned profiles" icon={FileText} label="Total prescriptions" loading={loading} to="/prescriptions" value={data?.prescription_count ?? '—'} /><StatCard detail="Currently active" icon={Bell} label="Active medicine reminders" loading={loading} to="/medicine-reminders" value={data?.active_reminder_count ?? '—'} /><StatCard detail="Scheduled visits" icon={CalendarDays} label="Upcoming appointments" loading={loading} to="/appointments" value={data?.upcoming_appointment_count ?? '—'} /><StatCard detail="Private stored files" icon={FolderClosed} label="Medical documents" loading={loading} to="/medical-documents" value={data?.document_count ?? '—'} /></section>
    <section className="grid gap-4 xl:grid-cols-2">
      <article className="ui-panel p-4 sm:p-5"><div className="flex items-center justify-between"><div><h2 className="font-semibold text-slate-950">Today's medicine reminders</h2><p className="mt-1 text-xs text-slate-500">Notification delivery is not proof of medication use.</p></div><Bell className="h-4 w-4 text-slate-400" /></div>{loading ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : data?.today_reminders.length ? <ul className="mt-3 divide-y">{data.today_reminders.slice(0, 5).map((item) => <li className="flex justify-between gap-2 py-2 text-sm" key={item.id}><span>{item.title}</span><span className="text-xs text-slate-500">{item.times.join(', ')}</span></li>)}</ul> : <div className="mt-4 rounded-lg bg-slate-50 p-4 text-sm text-slate-500">No reminders scheduled today. <Link className="font-semibold text-blue-700" to="/medicine-reminders">Manage reminders</Link></div>}</article>
      <article className="ui-panel p-4 sm:p-5"><div className="flex items-center justify-between"><div><h2 className="font-semibold text-slate-950">Upcoming appointments</h2><p className="mt-1 text-xs text-slate-500">Your next scheduled visits</p></div><CalendarDays className="h-4 w-4 text-slate-400" /></div>{loading ? <p className="mt-4 text-sm text-slate-500">Loading…</p> : data?.upcoming_appointments.length ? <ul className="mt-3 divide-y">{data.upcoming_appointments.slice(0, 5).map((item) => <li className="flex justify-between gap-2 py-2 text-sm" key={item.id}><span>{item.facility_name}</span><span className="text-xs text-slate-500">{item.appointment_date} {item.appointment_time.slice(0, 5)}</span></li>)}</ul> : <div className="mt-4 rounded-lg bg-slate-50 p-4 text-sm text-slate-500">No upcoming appointments. <Link className="font-semibold text-blue-700" to="/appointments">Add an appointment</Link></div>}</article>
    </section>
    <section className="grid gap-4 xl:grid-cols-2">
      <article className="ui-panel p-4 sm:p-5"><div className="mb-4 flex items-center justify-between"><div><h2 className="font-semibold text-slate-950">Recently added prescriptions</h2><p className="mt-1 text-xs text-slate-500">Latest prescription records</p></div><Link className="text-xs font-semibold text-blue-700" to="/prescriptions">View all</Link></div>{loading ? <p className="text-sm text-slate-500">Loading…</p> : !data?.recent_prescriptions.length ? <div className="rounded-lg border border-dashed p-6 text-center"><p className="text-sm text-slate-600">No prescriptions yet.</p><Link className="mt-2 inline-flex items-center gap-1 text-sm font-semibold text-blue-700" to="/prescriptions/new"><Plus className="h-4 w-4" />Upload a prescription</Link></div> : <ul className="divide-y">{data.recent_prescriptions.map((item) => <li className="py-3" key={item.id}><Link className="font-medium text-slate-900 hover:text-blue-700" to={`/prescriptions/${item.id}`}>{item.prescriber_name || 'Prescription record'}</Link><p className="mt-1 text-xs text-slate-500">{item.issued_on ? `Issued ${item.issued_on}` : `Added ${new Date(item.created_at).toLocaleDateString()}`}</p></li>)}</ul>}</article>
      <article className="ui-panel p-4 sm:p-5"><div className="mb-3 flex items-center justify-between"><div><h2 className="font-semibold text-slate-950">Recent medical documents</h2><p className="mt-1 text-xs text-slate-500">All privately stored document categories</p></div><FolderClosed className="h-4 w-4 text-slate-400" /></div>{loading ? <p className="text-sm text-slate-500">Loading…</p> : data?.recent_documents.length ? <ul className="divide-y">{data.recent_documents.map((doc) => <li className="py-2 text-sm" key={doc.id}><Link className="font-medium text-slate-800 hover:text-blue-700" to="/medical-documents">{doc.title || doc.original_filename}</Link><span className="ml-2 text-xs text-slate-500">{doc.document_type.replace(/_/g, ' ')}</span></li>)}</ul> : <p className="py-6 text-center text-sm text-slate-500">No documents yet.</p>}</article>
    </section>
    <section className="grid gap-4 lg:grid-cols-2"><article className="ui-panel p-4 sm:p-5"><h2 className="font-semibold text-slate-950">Nearby hospitals</h2><p className="mt-1 text-xs text-slate-500">Search by city or area. Device location is not requested here.</p><form className="mt-3 flex gap-2" onSubmit={searchNearby}><input aria-label="Hospital location" className="ui-field min-w-0 flex-1 px-3 text-sm" disabled={nearbyLoading} onChange={(e) => setNearbyQuery(e.target.value)} placeholder="City or area" value={nearbyQuery} /><button aria-label="Search nearby hospitals" className="ui-button ui-button-primary min-h-11 px-3" disabled={nearbyLoading || !nearbyQuery.trim()} type="submit">{nearbyLoading ? <span aria-label="Searching" className="h-4 w-4 animate-spin rounded-full border-2 border-blue-200 border-t-white" role="status" /> : <Search aria-hidden="true" className="h-4 w-4" />}</button></form>{nearbyLoading && <p className="mt-2 text-xs text-slate-500" role="status">Finding hospitals near {nearbyQuery.trim()}…</p>}{nearbyArea && <p className="mt-2 text-xs text-slate-500">Resolved area: {nearbyArea}</p>}{nearbyError && <p className="mt-2 text-xs text-red-700" role="alert">{nearbyError}</p>}{nearby.map((place) => <p className="mt-2 text-sm" key={place.place_id}>{place.name}{place.address ? ` · ${place.address}` : ''}</p>)}{!nearby.length && !nearbyLoading && !nearbyError && <p className="mt-3 text-xs text-slate-500">Search a locality to see live provider results.</p>}<Link className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-blue-700" to="/nearby-healthcare"><MapPin className="h-3.5 w-3.5" />Open nearby healthcare map</Link></article>
      <article className="ui-panel p-4 shadow-sm sm:p-5"><div className="flex items-center gap-2"><Activity className="h-4 w-4 text-blue-700" /><h2 className="font-semibold text-slate-950">Quick actions</h2></div><div className="mt-4 grid gap-2 sm:grid-cols-2"><QuickLink to="/prescriptions/new" icon={Upload} text="Upload prescription" /><QuickLink to="/appointments" icon={CalendarDays} text="Add appointment" /><QuickLink to="/health-records" icon={HeartPulse} text="Health records" /><QuickLink to="/profile" icon={UserRound} text="Manage profile" /></div></article></section>
  </div>;
}

function QuickLink({ to, icon: Icon, text }: { to: string; icon: LucideIcon; text: string }) { return <Link className="flex min-h-11 items-center gap-2 rounded-lg border border-slate-200 px-3 text-sm font-medium text-slate-700 hover:border-blue-200 hover:bg-blue-50/60 hover:text-blue-800" to={to}><Icon className="h-4 w-4" />{text}</Link>; }
