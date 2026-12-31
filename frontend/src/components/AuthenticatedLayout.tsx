import { useEffect, useRef, useState, type FormEvent } from 'react';
import {
  Activity,
  Bell,
  CalendarDays,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileText,
  FolderClosed,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Search,
  UserRound,
  X,
  type LucideIcon,
} from 'lucide-react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { useAuth } from '../features/auth/AuthContext';

const navigation: Array<{ label: string; to: string; icon: LucideIcon }> = [
  { label: 'Dashboard', to: '/dashboard', icon: LayoutDashboard },
  { label: 'Prescriptions', to: '/prescriptions', icon: FileText },
  { label: 'Medicine reminders', to: '/medicine-reminders', icon: Bell },
  { label: 'Appointments', to: '/appointments', icon: CalendarDays },
  { label: 'Medical documents', to: '/medical-documents', icon: FolderClosed },
  { label: 'Nearby healthcare', to: '/nearby-healthcare', icon: MapPin },
  { label: 'Health records', to: '/health-records', icon: HeartPulse },
  { label: 'My profile', to: '/profile', icon: UserRound },
];

function pageTitle(pathname: string): string {
  if (pathname === '/dashboard') return 'Dashboard';
  const item = navigation.find((entry) => entry.to === pathname);
  if (item) return item.label;
  if (pathname === '/reminders') return 'Medicine reminders';
  if (pathname === '/documents') return 'Medical documents';
  if (pathname === '/prescriptions/new') return 'Upload prescription';
  if (pathname.startsWith('/prescriptions/')) return 'Prescription details';
  return 'Medi AI';
}

function NavigationItems({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  return (
    <nav aria-label="Main navigation" className="space-y-1">
      {navigation.map(({ label, to, icon: Icon }) => (
        <NavLink
          aria-label={label}
          className={({ isActive }) => [
            'group flex min-h-10 items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600',
            collapsed ? 'justify-center' : 'md:justify-center lg:justify-start',
            isActive ? 'bg-blue-50 text-blue-800' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-950',
          ].join(' ')}
          key={to}
          onClick={onNavigate}
          title={label}
          to={to}
          end={to === '/dashboard' || to === '/prescriptions/new'}
        >
          <Icon aria-hidden="true" className="h-[18px] w-[18px] shrink-0" strokeWidth={1.8} />
          {!collapsed && <span className="hidden min-w-0 flex-1 truncate lg:block">{label}</span>}
        </NavLink>
      ))}
    </nav>
  );
}

export function AuthenticatedLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const title = pageTitle(location.pathname);
  const displayName = user?.display_name?.trim() || user?.email || 'Account';
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [searchText, setSearchText] = useState(new URLSearchParams(location.search).get('q') ?? '');
  const mobileTriggerRef = useRef<HTMLButtonElement>(null);
  const mobileDrawerRef = useRef<HTMLElement>(null);
  const mobileCloseRef = useRef<HTMLButtonElement>(null);
  const profileTriggerRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    setDrawerOpen(false);
    setProfileOpen(false);
    setSearchText(new URLSearchParams(location.search).get('q') ?? '');
  }, [location.pathname, location.search]);

  useEffect(() => {
    if (!drawerOpen) return;
    mobileCloseRef.current?.focus();
    const handleDrawerKeys = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setDrawerOpen(false);
        return;
      }
      if (event.key !== 'Tab' || !mobileDrawerRef.current) return;
      const focusable = Array.from(mobileDrawerRef.current.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      ));
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', handleDrawerKeys);
    const priorOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', handleDrawerKeys);
      document.body.style.overflow = priorOverflow;
      mobileTriggerRef.current?.focus();
    };
  }, [drawerOpen]);

  useEffect(() => {
    if (!profileOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setProfileOpen(false);
        profileTriggerRef.current?.focus();
      }
    };
    document.addEventListener('keydown', closeOnEscape);
    return () => document.removeEventListener('keydown', closeOnEscape);
  }, [profileOpen]);

  function handleLogout() {
    setProfileOpen(false);
    logout();
    navigate('/login', { replace: true });
  }

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = searchText.trim();
    navigate(query ? `/prescriptions?q=${encodeURIComponent(query)}` : '/prescriptions');
  }

  const sidebarWidth = collapsed ? 'md:pl-[76px]' : 'md:pl-[76px] lg:pl-64';

  return (
    <div className={`min-h-screen bg-slate-50 ${sidebarWidth}`}>
      <aside className={`fixed inset-y-0 left-0 z-30 hidden border-r border-slate-200 bg-white md:flex md:flex-col ${collapsed ? 'w-[76px]' : 'w-[76px] lg:w-64'}`}>
        <Link aria-label="Medi AI dashboard" className={`flex h-[76px] shrink-0 items-center border-b border-slate-100 ${collapsed ? 'justify-center px-3' : 'justify-center px-3 lg:justify-start lg:gap-3 lg:px-5'}`} to="/dashboard">
          <span aria-hidden="true" className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-blue-700 text-white"><Activity className="h-5 w-5" strokeWidth={2} /></span>
          {!collapsed && <span className="hidden min-w-0 lg:block"><span className="block text-[17px] font-bold tracking-tight text-slate-950">Medi AI</span><span className="block text-[11px] font-medium tracking-wide text-slate-500">PERSONAL HEALTHCARE</span></span>}
        </Link>
        <div className={`flex-1 overflow-y-auto py-6 ${collapsed ? 'px-2.5' : 'px-2.5 lg:px-3'}`}>
          {!collapsed && <p className="mb-2 hidden px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400 lg:block">Workspace</p>}
          <NavigationItems collapsed={collapsed} />
        </div>
        <div className={`border-t border-slate-100 py-3 ${collapsed ? 'px-2.5' : 'px-2.5 lg:px-3'}`}>
          <div className={`mb-2 flex items-center rounded-lg bg-slate-50 py-2 ${collapsed ? 'justify-center px-1' : 'justify-center px-1 lg:justify-start lg:gap-3 lg:px-2'}`} title={`${displayName} · ${user?.email ?? ''}`}>
            <span aria-hidden="true" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-blue-100 text-sm font-semibold text-blue-800">{displayName.slice(0, 1).toUpperCase()}</span>
            {!collapsed && <span className="hidden min-w-0 lg:block"><span className="block truncate text-sm font-semibold text-slate-800">{displayName}</span><span className="block truncate text-xs text-slate-500">{user?.email}</span></span>}
          </div>
          <div className="hidden gap-1 lg:flex">
            <button aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} className="flex min-h-10 flex-1 items-center justify-center gap-2 rounded-lg px-2 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600" onClick={() => setCollapsed((value) => !value)} type="button">
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <><ChevronLeft className="h-4 w-4" /><span>Collapse sidebar</span></>}
            </button>
            {!collapsed && <button aria-label="Log out" className="grid h-10 w-10 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800" onClick={handleLogout} title="Log out" type="button"><LogOut className="h-4 w-4" /></button>}
          </div>
        </div>
      </aside>

      {drawerOpen && <div className="fixed inset-0 z-50 lg:hidden">
        <button aria-label="Close navigation" className="absolute inset-0 bg-slate-950/35" onClick={() => setDrawerOpen(false)} type="button" />
        <aside aria-label="Mobile navigation drawer" aria-modal="true" className="relative flex h-full w-[min(21rem,86vw)] flex-col border-r border-slate-200 bg-white shadow-2xl" id="mobile-navigation" ref={mobileDrawerRef} role="dialog" tabIndex={-1}>
          <div className="flex h-[72px] items-center justify-between border-b border-slate-100 px-4">
            <Link className="flex items-center gap-3" onClick={() => setDrawerOpen(false)} to="/dashboard"><span aria-hidden="true" className="grid h-9 w-9 place-items-center rounded-xl bg-blue-700 text-white"><Activity className="h-5 w-5" /></span><span><span className="block font-bold text-slate-950">Medi AI</span><span className="block text-[10px] font-semibold tracking-wide text-slate-500">PERSONAL HEALTHCARE</span></span></Link>
            <button aria-label="Close navigation" className="grid h-9 w-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100" onClick={() => setDrawerOpen(false)} ref={mobileCloseRef} type="button"><X className="h-5 w-5" /></button>
          </div>
          <div className="flex-1 overflow-y-auto px-3 py-5"><p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">Workspace</p><NavigationItems onNavigate={() => setDrawerOpen(false)} /></div>
          <div className="border-t border-slate-100 p-4"><div className="mb-3 flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-full bg-blue-100 text-sm font-semibold text-blue-800">{displayName.slice(0, 1).toUpperCase()}</span><span className="min-w-0"><span className="block truncate text-sm font-semibold text-slate-800">{displayName}</span><span className="block truncate text-xs text-slate-500">{user?.email}</span></span></div><button className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-sm font-medium text-slate-600 hover:bg-slate-100" onClick={handleLogout} type="button"><LogOut className="h-4 w-4" />Log out</button></div>
        </aside>
      </div>}

      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="flex min-h-[76px] items-center gap-3 px-4 sm:px-6 lg:px-8">
          <button aria-controls="mobile-navigation" aria-expanded={drawerOpen} aria-label="Open navigation" className="grid h-10 w-10 shrink-0 place-items-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 md:hidden" onClick={() => setDrawerOpen(true)} ref={mobileTriggerRef} type="button"><Menu className="h-5 w-5" /></button>
          <div className="min-w-0 flex-1">
            <nav aria-label="Breadcrumb" className="mb-1 flex items-center gap-1.5 text-xs text-slate-500">
              {location.pathname === '/dashboard' ? <span>Workspace</span> : <><Link className="hover:text-blue-700" to="/dashboard">Workspace</Link><span aria-hidden="true">/</span><span className="truncate text-slate-700">{title}</span></>}
            </nav>
            <h1 className="truncate text-lg font-semibold tracking-tight text-slate-950 sm:text-xl">{title}</h1>
          </div>
          <form className="hidden w-full max-w-[20rem] items-center rounded-lg border border-slate-200 bg-slate-50 px-3 focus-within:border-blue-400 focus-within:bg-white focus-within:ring-2 focus-within:ring-blue-100 md:flex" onSubmit={submitSearch} role="search">
            <Search aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />
            <input aria-label="Search prescriptions" className="h-10 min-w-0 flex-1 bg-transparent px-2 text-sm text-slate-800 outline-none placeholder:text-slate-400" onChange={(event) => setSearchText(event.target.value)} placeholder="Search prescriptions" type="search" value={searchText} />
            <span aria-hidden="true" className="hidden rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] text-slate-400 lg:inline">Enter</span>
          </form>
          <div className="relative shrink-0">
            <button aria-expanded={profileOpen} aria-haspopup="menu" className="flex min-h-10 items-center gap-2 rounded-lg px-1.5 text-left hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 sm:px-2" onClick={() => setProfileOpen((value) => !value)} ref={profileTriggerRef} type="button">
              <span aria-hidden="true" className="grid h-9 w-9 place-items-center rounded-full bg-blue-100 text-sm font-semibold text-blue-800">{displayName.slice(0, 1).toUpperCase()}</span>
              <span className="hidden max-w-32 sm:block"><span className="block truncate text-sm font-semibold text-slate-800">{displayName}</span><span className="block truncate text-xs text-slate-500">{user?.email}</span></span>
              <ChevronDown aria-hidden="true" className="hidden h-4 w-4 text-slate-400 sm:block" />
            </button>
            {profileOpen && <div className="ui-panel absolute right-0 top-full z-40 mt-2 w-64 p-2" role="menu"><div className="border-b border-slate-100 px-3 py-2"><p className="truncate text-sm font-semibold text-slate-900">{displayName}</p><p className="truncate text-xs text-slate-500">{user?.email}</p></div><Link className="mt-1 flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-slate-50" onClick={() => setProfileOpen(false)} role="menuitem" to="/profile"><UserRound className="h-4 w-4" />My profile</Link><button className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50" onClick={handleLogout} role="menuitem" type="button"><LogOut className="h-4 w-4" />Log out</button></div>}
          </div>
        </div>
        <form className="flex items-center gap-2 px-4 pb-3 md:hidden" onSubmit={submitSearch} role="search"><Search className="h-4 w-4 text-slate-400" /><input aria-label="Search prescriptions" className="h-9 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-slate-400" onChange={(event) => setSearchText(event.target.value)} placeholder="Search prescriptions" type="search" value={searchText} /><button className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-600" type="submit">Search</button></form>
      </header>
      <main className="mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8 lg:py-9"><Outlet /></main>
    </div>
  );
}
