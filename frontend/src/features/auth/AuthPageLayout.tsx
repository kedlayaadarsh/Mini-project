import type { PropsWithChildren } from 'react';
import { Link } from 'react-router-dom';

type AuthPageLayoutProps = PropsWithChildren<{
  title: string;
  description: string;
}>;

export function AuthPageLayout({ title, description, children }: AuthPageLayoutProps) {
  return (
    <main className="min-h-screen bg-slate-50 lg:grid lg:grid-cols-2">
      <section className="flex min-h-56 flex-col justify-between bg-blue-800 px-7 py-8 text-white sm:px-12 lg:min-h-screen lg:px-16 lg:py-14">
        <Link className="text-xl font-bold tracking-tight" to="/login">Medi AI</Link>
        <div className="max-w-md pb-4 lg:pb-16">
          <p className="mb-3 text-sm font-semibold uppercase tracking-[0.18em] text-blue-200">Care, clearly organized</p>
          <h1 className="text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">Your health records, in one secure place.</h1>
          <p className="mt-4 text-base leading-7 text-blue-100">Keep prescriptions and care information organized for the people you manage.</p>
        </div>
        <p className="hidden text-xs text-blue-200 lg:block">Medi AI · Personal health record organization</p>
      </section>
      <section className="flex items-center justify-center px-5 py-10 sm:px-8 lg:px-12">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-9">
          <p className="text-sm font-semibold text-blue-700">Welcome to Medi AI</p>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight text-slate-950">{title}</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">{description}</p>
          <div className="mt-7">{children}</div>
        </div>
      </section>
    </main>
  );
}
