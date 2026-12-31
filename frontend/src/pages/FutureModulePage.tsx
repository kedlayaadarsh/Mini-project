import { ArrowLeft, CircleDashed } from 'lucide-react';
import { Link } from 'react-router-dom';

export function FutureModulePage({ title, description }: { title: string; description: string }) {
  return (
    <section className="mx-auto max-w-3xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-9">
      <span className="grid h-11 w-11 place-items-center rounded-xl bg-slate-50 text-slate-500"><CircleDashed aria-hidden="true" className="h-5 w-5" /></span>
      <p className="mt-5 text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Workspace module</p>
      <h2 className="mt-2 text-xl font-semibold tracking-tight text-slate-950">{title}</h2>
      <p className="mt-2 max-w-xl text-sm leading-6 text-slate-600">{description}</p>
      <p className="mt-5 inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600">Not configured yet</p>
      <div className="mt-7 border-t border-slate-100 pt-5"><Link className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 px-3.5 text-sm font-semibold text-slate-700 hover:bg-slate-50" to="/dashboard"><ArrowLeft className="h-4 w-4" />Back to dashboard</Link></div>
    </section>
  );
}
