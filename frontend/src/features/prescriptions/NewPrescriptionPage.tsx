import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { ApiError } from '../../services/api';
import { patientService, type PatientProfile } from './patientService';
import {
  MAX_PRESCRIPTION_UPLOAD_BYTES,
  prescriptionProcessingService,
  validatePrescriptionUpload,
} from './prescriptionProcessingService';

function formatBytes(size: number): string {
  if (size < 1024) return `${size} bytes`;
  return size < 1024 * 1024 ? `${(size / 1024).toFixed(1)} KB` : `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

export function NewPrescriptionPage() {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [profiles, setProfiles] = useState<PatientProfile[]>([]);
  const [profileId, setProfileId] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [error, setError] = useState('');
  const [isLoadingProfiles, setIsLoadingProfiles] = useState(true);
  const [isUploading, setIsUploading] = useState(false);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    let active = true;
    void patientService.list().then((items) => {
      if (!active) return;
      setProfiles(items);
      const selfProfile = items.find((profile) => profile.relationship_label?.trim().toLowerCase() === 'self');
      if (selfProfile) setProfileId(selfProfile.id);
      else setError('Your self patient profile is unavailable. Refresh the page or try again shortly.');
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof ApiError ? cause.message : 'Unable to load patient profiles.');
    }).finally(() => { if (active) setIsLoadingProfiles(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!file || !file.type.startsWith('image/')) {
      setPreviewUrl('');
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function chooseFile(next: File | undefined) {
    setError('');
    if (!next) return;
    const validationError = validatePrescriptionUpload(next);
    if (validationError) {
      setFile(null);
      setError(validationError);
      return;
    }
    setFile(next);
    setProgress(0);
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !profileId) {
      setError(!profileId ? 'Select a patient profile for this prescription.' : 'Choose a document to upload.');
      return;
    }
    setError('');
    setIsUploading(true);
    try {
      const result = await prescriptionProcessingService.upload(file, profileId, setProgress);
      navigate(`/prescriptions/${result.prescription_id}`);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Unable to upload this document. Please try again.');
    } finally {
      setIsUploading(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <p className="text-sm font-semibold text-blue-700">Prescription workflow · Step 1 of 3</p>
        <h2 className="mt-1 text-2xl font-semibold text-slate-950">Upload a prescription</h2>
        <p className="mt-2 text-sm text-slate-600">Choose the patient profile and upload a clear image or PDF of the original document.</p>
      </div>

      <form className="space-y-5 ui-panel p-5 shadow-sm sm:p-7" onSubmit={(event) => void submit(event)}>
        <label className="block">
          <span className="text-sm font-semibold text-slate-800">Patient profile</span>
          <select aria-label="Patient profile" className="mt-2 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100" data-testid="patient-profile-select" disabled={isLoadingProfiles || profiles.length === 0} onChange={(event) => setProfileId(event.target.value)} value={profileId}>
            <option value="">{isLoadingProfiles ? 'Loading profiles…' : profiles.length ? 'Select a patient profile' : 'No patient profiles available'}</option>
            {profiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.display_name}</option>)}
          </select>
          {!isLoadingProfiles && profiles.length === 0 && <span className="mt-2 block text-sm text-amber-800">Your account profile could not be loaded. Try refreshing before uploading.</span>}
        </label>

        <div>
          <input accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,image/png,image/jpeg,image/gif,image/webp,application/pdf" className="sr-only" data-testid="prescription-file-input" onChange={(event) => chooseFile(event.target.files?.[0])} ref={inputRef} type="file" />
          <button className="flex min-h-48 w-full flex-col items-center justify-center rounded-xl border-2 border-dashed border-blue-200 bg-blue-50/50 px-5 text-center hover:border-blue-400 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-60" disabled={isUploading} onClick={() => inputRef.current?.click()} onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); chooseFile(event.dataTransfer.files[0]); }} type="button">
            <span className="text-sm font-semibold text-blue-800">Drop a file here or browse</span>
            <span className="mt-2 text-xs text-slate-600">PNG, JPEG, GIF, WebP or PDF · up to {MAX_PRESCRIPTION_UPLOAD_BYTES / (1024 * 1024)} MiB</span>
          </button>
        </div>

        {file && <div className="rounded-lg border border-slate-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0"><p className="truncate text-sm font-semibold text-slate-900">{file.name}</p><p className="mt-1 text-xs text-slate-500">{formatBytes(file.size)}</p></div>
            <button className="text-sm font-semibold text-blue-700 hover:text-blue-900" disabled={isUploading} onClick={() => { setFile(null); if (inputRef.current) inputRef.current.value = ''; }} type="button">Remove</button>
          </div>
          {previewUrl && <img alt="Selected prescription preview" className="mt-4 max-h-80 w-full rounded-lg bg-slate-50 object-contain" src={previewUrl} />}
        </div>}

        {isUploading && <div aria-live="polite" className="space-y-2" role="status"><div className="flex justify-between text-xs text-slate-600"><span>Uploading document</span><span>{progress}%</span></div><div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-blue-600 transition-[width]" style={{ width: `${progress}%` }} /></div></div>}
        {error && <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800" role="alert">{error}</p>}
        <div className="flex justify-end"><button className="rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50" disabled={isUploading || isLoadingProfiles || !profiles.length || !file || !profileId} type="submit">{isUploading ? 'Uploading…' : 'Upload prescription'}</button></div>
      </form>
    </div>
  );
}
