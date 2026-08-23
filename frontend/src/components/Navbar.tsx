import { useState } from 'react';
import { Building2, ChevronDown, HelpCircle, LogOut, Moon, Radio, ShieldCheck, Sun } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { cn } from '../utils/helpers';

export default function Navbar() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [loggingOut, setLoggingOut] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);

  async function handleLogout() {
    setLoggingOut(true);
    try { await logout(); } finally { setLoggingOut(false); }
  }

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-surface/95 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-[1680px] items-center justify-between gap-5 px-4 lg:px-7">
        <div className="flex min-w-0 items-center gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-primary/30 bg-primary/10 text-primary">
              <ShieldCheck className="h-5 w-5" strokeWidth={1.8} />
            </div>
            <div className="leading-none">
              <p className="text-[13px] font-extrabold tracking-[0.24em] text-text-primary">TRUSTGRAPH</p>
              <p className="mt-1 text-[9px] font-semibold uppercase tracking-[0.16em] text-text-muted">Investigation intelligence</p>
            </div>
          </div>
          <div className="hidden h-8 w-px bg-border xl:block" />
          <div className="hidden items-center gap-2 rounded-lg bg-surface-secondary px-3 py-2 xl:flex">
            <Building2 className="h-4 w-4 text-text-muted" />
            <div className="leading-none">
              <p className="text-[10px] font-bold uppercase tracking-wider text-text-muted">Institution workspace</p>
              <p className="mt-1 text-xs font-semibold text-text-primary">Bank Fraud Operations · Internal</p>
            </div>
          </div>
        </div>

        <div className="hidden items-center gap-3 md:flex">
          <div className="flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 dark:border-emerald-900/60 dark:bg-emerald-950/30">
            <Radio className="h-3.5 w-3.5 animate-pulse text-emerald-600" />
            <span className="text-[10px] font-bold uppercase tracking-widest text-emerald-700 dark:text-emerald-300">Monitoring active</span>
          </div>
          <div className="hidden items-center gap-2 text-[10px] font-semibold uppercase tracking-widest text-text-muted lg:flex">
            <span className="h-2 w-2 rounded-full bg-primary" />
            Evidence chain ready
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button type="button" onClick={toggleTheme} className="hidden items-center gap-2 rounded-lg border border-border bg-surface-secondary px-2.5 py-2 text-text-muted transition hover:text-text-primary sm:flex" aria-label="Toggle theme">
            {theme === 'dark' ? <Moon className="h-3.5 w-3.5 text-primary" /> : <Sun className="h-3.5 w-3.5 text-warning" />}
            <span className="text-[10px] font-bold uppercase tracking-wider">{theme}</span>
          </button>
          <button type="button" className="hidden rounded-lg border border-border bg-surface-secondary p-2 text-text-muted transition hover:text-text-primary lg:block" title="Investigator help" aria-label="Investigator help">
            <HelpCircle className="h-4 w-4" />
          </button>
          <div className="relative">
            <button type="button" onClick={() => setShowUserMenu((value) => !value)} aria-haspopup="true" aria-expanded={showUserMenu} className="flex items-center gap-2 rounded-lg border border-border bg-surface-secondary px-2.5 py-2 text-text-secondary transition hover:border-text-muted hover:text-text-primary">
              <div className="flex h-6 w-6 items-center justify-center rounded-full bg-primary/15 text-xs font-bold uppercase text-primary">{user?.username?.[0] ?? 'I'}</div>
              <span className="hidden text-xs font-semibold sm:block">{user?.username ?? 'Investigator'}</span>
              <ChevronDown className={cn('h-3.5 w-3.5 transition-transform', showUserMenu && 'rotate-180')} />
            </button>
            {showUserMenu && (
              <div className="absolute right-0 mt-2 w-56 overflow-hidden rounded-xl border border-border bg-surface shadow-xl">
                <div className="border-b border-border px-4 py-3">
                  <p className="text-sm font-semibold text-text-primary">{user?.username ?? 'Investigator'}</p>
                  <p className="mt-1 text-[11px] text-text-muted">{user?.role ?? 'Investigator SOC-L2'}</p>
                </div>
                <button type="button" onClick={handleLogout} disabled={loggingOut} className="flex w-full items-center gap-2.5 px-4 py-3 text-left text-sm text-text-secondary transition hover:bg-critical/10 hover:text-critical disabled:opacity-50">
                  <LogOut className="h-4 w-4" />
                  {loggingOut ? 'Signing out…' : 'Sign out of workspace'}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
      <div className="flex items-center justify-between border-t border-border bg-surface-secondary/60 px-4 py-2 text-[10px] font-semibold uppercase tracking-widest text-text-muted md:hidden">
        <span className="flex items-center gap-2"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" /> Monitoring active</span>
        <span>Internal B2B console</span>
      </div>
    </header>
  );
}
