import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  BarChart3,
  BriefcaseBusiness,
  History,
  LogOut,
  Menu,
  MessageSquarePlus,
  Settings,
  Sparkles,
  X,
} from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { api } from '@/services/api';
import { cn } from '@/utils/cn';

const NAV_ITEMS = [
  { to: '/chat', label: 'New Chat', icon: MessageSquarePlus, exact: true },
  { to: '/history', label: 'Chat History', icon: History },
  { to: '/resume-jobs', label: 'Resume & Jobs', icon: BriefcaseBusiness },
  { to: '/analytics', label: 'Analytics Dashboard', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const { data: health } = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 60000,
    retry: 1,
  });

  const aiReady = Boolean(health?.gemini_configured);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-navy-950/40 backdrop-blur-[1px] lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200/80 bg-white transition-transform duration-200 lg:static lg:translate-x-0',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-100 px-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-navy-900 to-teal-600 text-white shadow-sm">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-navy-900">ALUMNX AI</div>
              <div className="text-[11px] font-medium text-teal-700">Career Assistant</div>
            </div>
          </div>
          <button
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all',
                  isActive
                    ? 'bg-teal-50 text-teal-800 ring-1 ring-inset ring-teal-600/15'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-navy-900'
                )
              }
            >
              <Icon className="h-[18px] w-[18px] shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-100 p-4">
          <div className="rounded-xl bg-slate-50 p-3 ring-1 ring-slate-200/70">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                KB Status
              </span>
              <span className="text-[11px] font-semibold text-teal-700">
                {health ? `${health.kb_indexed_chunks} chunks` : '—'}
              </span>
            </div>
            <div className="mt-1.5 text-xs text-slate-600">
              Grounded in the approved Alumnx AI Labs Knowledge Base.
            </div>
          </div>

          <div className="mt-3 flex items-center justify-between gap-2 rounded-xl px-2 py-1.5">
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold text-navy-900">
                {user?.full_name}
              </div>
              <div className="truncate text-xs text-slate-500">{user?.email}</div>
            </div>
            <button
              onClick={handleLogout}
              title="Sign out"
              className="rounded-lg p-2 text-slate-500 transition hover:bg-rose-50 hover:text-rose-600"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200/80 bg-white px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:block">
              <h1 className="text-sm font-bold text-navy-900">ALUMNX AI</h1>
              <p className="text-[11px] text-slate-500">Your Intelligent Career Assistant</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <div
              className={cn(
                'flex items-center gap-2 rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset',
                aiReady
                  ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20'
                  : 'bg-amber-50 text-amber-800 ring-amber-600/20'
              )}
            >
              <span
                className={cn(
                  'h-2 w-2 rounded-full',
                  aiReady ? 'animate-pulse bg-emerald-500' : 'bg-amber-500'
                )}
              />
              <span className="hidden sm:inline">
                {aiReady ? 'Gemini AI Active' : 'Awaiting Gemini API Key'}
              </span>
              <span className="sm:hidden">{aiReady ? 'Online' : 'Setup'}</span>
            </div>

            <button
              onClick={() => navigate('/settings')}
              className="rounded-xl border border-slate-200 p-2 text-slate-600 transition hover:bg-slate-50 hover:text-navy-900"
              title="Settings"
            >
              <Settings className="h-4 w-4" />
            </button>

            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-navy-900 text-xs font-bold text-white">
              {(user?.full_name || 'U')
                .split(' ')
                .map((p) => p[0])
                .join('')
                .slice(0, 2)
                .toUpperCase()}
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto scrollbar-thin">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
