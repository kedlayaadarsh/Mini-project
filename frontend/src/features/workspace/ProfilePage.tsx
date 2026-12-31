import { useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext';
import { ApiError } from '../../services/api';
import { WorkspaceStatus } from './WorkspaceStatus';
import { workspaceService, type Profile } from './workspaceService';

export function ProfilePage() {
  const { updateUser } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [name, setName] = useState('');
  const [birthDate, setBirthDate] = useState('');
  const [editing, setEditing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  async function load() {
    setLoading(true); setError('');
    try { const result = await workspaceService.profile(); setProfile(result); setName(result.display_name ?? ''); setBirthDate(result.patient_profile.date_of_birth ?? ''); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to load your profile.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setSuccess('');
    try { const result = await workspaceService.updateProfile({ display_name: name.trim(), date_of_birth: birthDate || null }); setProfile(result); setName(result.display_name ?? ''); setBirthDate(result.patient_profile.date_of_birth ?? ''); updateUser({ id: result.id, email: result.email, display_name: result.display_name, is_active: result.is_active, created_at: result.created_at }); setEditing(false); setSuccess('Profile updated.'); }
    catch (cause) { setError(cause instanceof ApiError ? cause.message : 'Unable to save profile.'); }
    finally { setBusy(false); }
  }

  return <div className="mx-auto max-w-3xl space-y-5"><section><h2 className="text-xl font-semibold text-slate-950">My profile</h2><p className="mt-1 text-sm text-slate-600">Your account and self patient profile.</p></section>{error && <WorkspaceStatus tone="error">{error}</WorkspaceStatus>}{success && <WorkspaceStatus tone="success">{success}</WorkspaceStatus>}{loading ? <WorkspaceStatus>Loading profile…</WorkspaceStatus> : profile && <section className="ui-panel p-5 shadow-sm"><div className="mb-5 flex items-center justify-between"><div><h3 className="font-semibold">Account details</h3><p className="mt-1 text-xs text-slate-500">Email and account status are read-only here.</p></div>{!editing && <button className="rounded-lg border px-3 py-2 text-sm font-medium" onClick={() => setEditing(true)} type="button">Edit profile</button>}</div>{editing ? <form className="space-y-4" onSubmit={save}><label className="block text-sm font-medium">Display name<input className="mt-1 block w-full rounded-lg border p-2.5" maxLength={200} onChange={(e) => setName(e.target.value)} required value={name} /></label><label className="block text-sm font-medium">Date of birth (optional)<input className="mt-1 block w-full rounded-lg border p-2.5" onChange={(e) => setBirthDate(e.target.value)} type="date" value={birthDate} /></label><div className="flex gap-2"><button className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50" disabled={busy} type="submit">{busy ? 'Saving…' : 'Save changes'}</button><button className="rounded-lg border px-4 py-2 text-sm" onClick={() => { setEditing(false); setName(profile.display_name ?? ''); setBirthDate(profile.patient_profile.date_of_birth ?? ''); }} type="button">Cancel</button></div></form> : <dl className="grid gap-4 sm:grid-cols-2"><Value label="Name" value={profile.display_name || 'Not provided'} /><Value label="Email" value={profile.email} /><Value label="Account status" value={profile.is_active ? 'Active' : 'Inactive'} /><Value label="Account created" value={new Date(profile.created_at).toLocaleDateString()} /><Value label="Patient profile name" value={profile.patient_profile.display_name} /><Value label="Date of birth" value={profile.patient_profile.date_of_birth || 'Not provided'} /></dl>}</section>}</div>;
}

function Value({ label, value }: { label: string; value: string }) { return <div><dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</dt><dd className="mt-1 text-sm text-slate-900">{value}</dd></div>; }
