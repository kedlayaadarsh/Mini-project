import { Link } from 'react-router-dom';

export function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-5xl items-center px-6 py-16">
      <section className="w-full rounded-2xl border border-slate-200 bg-white p-8 shadow-sm sm:p-12">
        <p className="mb-3 text-sm font-semibold tracking-wide text-blue-700">MEDI AI</p>
        <h1 className="text-3xl font-semibold tracking-tight text-slate-950">Page not found</h1>
        <p className="mt-3 text-base leading-7 text-slate-600">The page you requested does not exist.</p>
        <Link className="mt-6 inline-flex rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-800" to="/dashboard">
          Go to dashboard
        </Link>
      </section>
    </main>
  );
}
