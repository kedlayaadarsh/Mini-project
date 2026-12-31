import type { ReactNode } from 'react';

export function WorkspaceStatus({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'error' | 'success' }) {
  const styles = tone === 'error' ? 'border-red-200 bg-red-50 text-red-800' : tone === 'success' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-slate-200 bg-white text-slate-600';
  return <div className={`rounded-xl border p-4 text-sm ${styles}`} role={tone === 'error' ? 'alert' : 'status'}>{children}</div>;
}
