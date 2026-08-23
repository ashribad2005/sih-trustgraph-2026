import { useState, useCallback, useRef, useEffect } from 'react';
import { BarChart3, Briefcase, ChevronRight, Database, FileSearch, Landmark, Network, RefreshCw, ShieldCheck } from 'lucide-react';
import Navbar from '../components/Navbar';
import MetricsGrid from '../components/MetricsGrid';
import LiveAlertStream from '../components/LiveAlertStream';
import CaseDossierModal from '../components/CaseDossierModal';
import GlobalSearch from '../components/GlobalSearch';
import AlertFilters, { type RiskFilter, type StatusFilter, type TimeFilter } from '../components/AlertFilters';
import FraudActivityChart from '../components/FraudActivityChart';
import NetworkIntelligenceSummary from '../components/NetworkIntelligence';
import SystemStatus from '../components/SystemStatus';
import GovernmentBenchmarksPanel from '../components/GovernmentBenchmarksPanel';
import FraudGraphViewer from '../components/graph/FraudGraphViewer';
import type { Alert, Case } from '../types/case';
import { useCases } from '../hooks/useCases';
import { useDashboardMetrics } from '../hooks/useDashboardMetrics';
import { casesApi } from '../services/api';

const ALERT_REFRESH_MS = 30_000;
type WorkbenchView = 'command' | 'cases' | 'network' | 'benchmarks';

function fallbackDossier(alert: Alert): Case {
  return { id: alert.case_id, case_id: alert.case_id, tx_id: alert.tx_id, risk_score: alert.composite_risk_score, composite_risk_score: alert.composite_risk_score, risk_tier: alert.risk_tier, status: alert.status, created_at: alert.timestamp, sender_account_id: alert.sender_account_id, receiver_account_id: alert.receiver_account_id, amount: alert.amount, currency: alert.currency, graph_data: { nodes: [], edges: [] } };
}

const navItems: Array<{ id: WorkbenchView; label: string; caption: string; icon: typeof BarChart3 }> = [
  { id: 'command', label: 'Command centre', caption: 'Live posture', icon: BarChart3 },
  { id: 'cases', label: 'Case queue', caption: 'Triage & disposition', icon: Briefcase },
  { id: 'network', label: 'Network intelligence', caption: 'Entity relationships', icon: Network },
  { id: 'benchmarks', label: 'Official context', caption: 'Government signals', icon: Landmark },
];

export default function Dashboard() {
  const { cases: liveCases, loading: alertsLoading, error: alertsError, refreshCases: loadAlerts } = useCases();
  const { metrics, isLoading: metricsLoading, error: metricsError, refetch: refreshMetrics } = useDashboardMetrics();
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);
  const [dossierOpen, setDossierOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [riskFilter, setRiskFilter] = useState<RiskFilter>('ALL');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('ALL');
  const [timeFilter, setTimeFilter] = useState<TimeFilter>('24H');
  const [activeView, setActiveView] = useState<WorkbenchView>('command');
  const [networkCaseId, setNetworkCaseId] = useState('');
  const [networkCase, setNetworkCase] = useState<Case | null>(null);
  const [networkLoading, setNetworkLoading] = useState(false);
  const [networkError, setNetworkError] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => setAlerts(liveCases), [liveCases]);
  useEffect(() => {
    intervalRef.current = setInterval(loadAlerts, ALERT_REFRESH_MS);
    return () => { if (intervalRef.current) clearInterval(intervalRef.current); };
  }, [loadAlerts]);

  const handleAlertClick = useCallback(async (alert: Alert) => {
    try { setSelectedCase(await casesApi.getCaseDetails(alert.case_id)); } catch { setSelectedCase(fallbackDossier(alert)); }
    setDossierOpen(true);
  }, []);
  const handleCloseDossier = useCallback(() => { setDossierOpen(false); setTimeout(() => setSelectedCase(null), 300); }, []);
  const handleActionSuccess = useCallback((caseId: string, action: string) => {
    const statusMap: Record<string, Alert['status']> = { CONFIRM_FRAUD: 'CONFIRMED_FRAUD', RELEASE_HOLD: 'RELEASED', FALSE_POSITIVE: 'CLEARED', HOLD: 'MONITORING' };
    const newStatus = statusMap[action];
    if (newStatus) setAlerts((previous) => previous.map((alert) => alert.case_id === caseId ? { ...alert, status: newStatus } : alert));
  }, []);

  const filteredAlerts = alerts.filter((alert) => {
    const query = searchQuery.trim().toLowerCase();
    if (query && ![alert.tx_id, alert.case_id, alert.sender_account_id, alert.receiver_account_id].some((value) => value.toLowerCase().includes(query))) return false;
    if (riskFilter !== 'ALL' && alert.risk_tier !== riskFilter) return false;
    if (statusFilter !== 'ALL' && alert.status !== statusFilter) return false;
    const hoursByFilter: Record<TimeFilter, number> = { '1H': 1, '6H': 6, '24H': 24, '7D': 168 };
    const ageHours = (Date.now() - new Date(alert.timestamp).getTime()) / 3_600_000;
    return !Number.isFinite(ageHours) || ageHours <= hoursByFilter[timeFilter];
  });

  const environmentLabel = alertsError || metricsError ? 'Degraded' : 'Live';
  useEffect(() => {
    if (activeView !== 'network') return;
    const candidate = networkCaseId || alerts[0]?.case_id;
    if (!candidate) { setNetworkCase(null); return; }
    if (!networkCaseId) setNetworkCaseId(candidate);
    setNetworkLoading(true);
    setNetworkError(null);
    casesApi.getCaseDetails(candidate)
      .then((caseData) => setNetworkCase(caseData))
      .catch(() => setNetworkError('Unable to load this case graph. Open the case queue and try the dossier, or refresh the workspace.'))
      .finally(() => setNetworkLoading(false));
  }, [activeView, alerts, networkCaseId]);
  const activeNetwork = networkCase?.graph_data ?? selectedCase?.graph_data;

  return (
    <div className="min-h-screen bg-background text-text-primary">
      <Navbar />
      <div className="mx-auto flex max-w-[1680px] gap-5 px-4 py-5 lg:px-7">
        <aside className="hidden w-56 shrink-0 lg:block">
          <div className="sticky top-24 space-y-4">
            <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm"><div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-primary" /><span className="text-[10px] font-bold uppercase tracking-widest text-text-muted">Investigator workspace</span></div><p className="mt-3 text-sm font-semibold text-text-primary">Fraud operations desk</p><p className="mt-1 text-xs leading-relaxed text-text-muted">Decision support for trained banking investigators.</p></div>
            <nav className="rounded-2xl border border-border bg-surface p-2 shadow-sm" aria-label="Investigation workspace">
              {navItems.map(({ id, label, caption, icon: Icon }) => <button key={id} type="button" onClick={() => setActiveView(id)} className={`mb-1 flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left transition ${activeView === id ? 'bg-primary/10 text-primary' : 'text-text-secondary hover:bg-surface-secondary hover:text-text-primary'}`}><Icon className="h-4 w-4 shrink-0" /><span className="min-w-0 flex-1"><span className="block text-xs font-bold">{label}</span><span className="mt-0.5 block truncate text-[10px] text-text-muted">{caption}</span></span><ChevronRight className="h-3.5 w-3.5 opacity-50" /></button>)}
            </nav>
            <div className="rounded-2xl border border-border bg-surface p-4 shadow-sm"><div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-widest text-text-muted"><Database className="h-3.5 w-3.5" /> Data posture</div><div className="mt-3 space-y-3 text-xs"><div className="flex items-center justify-between"><span className="text-text-muted">Operational records</span><span className="font-mono font-semibold text-text-primary">{metrics.total_screened_transactions}</span></div><div className="flex items-center justify-between"><span className="text-text-muted">Official observations</span><span className="font-mono font-semibold text-text-primary">{metrics.government_observations ?? 0}</span></div><div className="flex items-center justify-between"><span className="text-text-muted">Evidence mode</span><span className="font-mono font-semibold text-primary">{metrics.blockchain_mode ?? 'MOCK'}</span></div></div></div>
          </div>
        </aside>

        <main className="min-w-0 flex-1">
          <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
            <div><div className="mb-2 flex items-center gap-2 text-[10px] font-bold uppercase tracking-[0.18em] text-primary"><span className="h-2 w-2 animate-pulse rounded-full bg-primary" /> {environmentLabel} · investigator view</div><h1 className="text-2xl font-bold tracking-tight text-text-primary sm:text-3xl">Fraud operations desk</h1><p className="mt-1 text-sm text-text-secondary">Prioritise cases, inspect connected entities, and preserve defensible evidence.</p></div>
            <div className="flex items-center gap-2"><button type="button" onClick={() => { void loadAlerts(); void refreshMetrics(); }} className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs font-semibold text-text-secondary transition hover:border-primary hover:text-primary"><RefreshCw className="h-3.5 w-3.5" /> Refresh workspace</button><span className="hidden rounded-lg border border-border bg-surface-secondary px-3 py-2 font-mono text-[10px] font-semibold text-text-muted sm:inline">TRUSTGRAPH · {metrics.blockchain_mode ?? 'MOCK'} EVIDENCE</span></div>
          </div>

          <div className="mb-4 flex gap-2 overflow-x-auto rounded-xl border border-border bg-surface p-1 lg:hidden">{navItems.map(({ id, label, icon: Icon }) => <button key={id} type="button" onClick={() => setActiveView(id)} className={`flex shrink-0 items-center gap-2 rounded-lg px-3 py-2 text-[10px] font-bold uppercase tracking-wider ${activeView === id ? 'bg-primary text-white' : 'text-text-muted'}`}><Icon className="h-3.5 w-3.5" /> {label}</button>)}</div>

          {activeView === 'command' && <>
            <div id="metrics" className="scroll-mt-24"><MetricsGrid metrics={metrics} loading={metricsLoading} error={metricsError} onRetry={refreshMetrics} /></div>
            <div className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-3"><div className="xl:col-span-2"><FraudActivityChart alerts={alerts} /></div><NetworkIntelligenceSummary metrics={metrics} /><SystemStatus backendOnline={!alertsError && !metricsError} aiOnline={!metricsError} blockchainOnline={!metricsError} blockchainMode={metrics.blockchain_mode} hasLiveCases={alerts.length > 0} /></div>
            <div className="mt-5"><GovernmentBenchmarksPanel /></div>
          </>}

          {activeView === 'cases' && <section id="alerts" className="scroll-mt-24"><div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-[1fr_auto] md:items-center"><div><p className="text-[10px] font-bold uppercase tracking-widest text-text-muted">Queue triage</p><h2 className="mt-1 text-lg font-bold text-text-primary">Open investigations <span className="font-mono text-primary">{filteredAlerts.length}</span></h2></div><GlobalSearch query={searchQuery} onQueryChange={setSearchQuery} /></div><AlertFilters riskFilter={riskFilter} setRiskFilter={setRiskFilter} statusFilter={statusFilter} setStatusFilter={setStatusFilter} timeFilter={timeFilter} setTimeFilter={setTimeFilter} /><div className="mt-4"><LiveAlertStream alerts={filteredAlerts} loading={alertsLoading} error={alertsError} onRetry={loadAlerts} onAlertClick={handleAlertClick} /></div></section>}

          {activeView === 'network' && <section><div className="mb-4 flex flex-wrap items-end justify-between gap-4"><div><p className="text-[10px] font-bold uppercase tracking-widest text-text-muted">Entity relationship analysis</p><h2 className="mt-1 text-lg font-bold text-text-primary">Network intelligence</h2><p className="mt-1 max-w-2xl text-sm text-text-secondary">Graph evidence loads automatically from the case queue. Inspect connected accounts, devices, IPs, and transfer paths without opening a separate modal first.</p></div><div className="flex items-center gap-2"><select value={networkCaseId} onChange={(event) => setNetworkCaseId(event.target.value)} disabled={!alerts.length} className="max-w-[260px] rounded-lg border border-border bg-surface px-3 py-2 text-xs font-semibold text-text-secondary outline-none"><option value="">{alerts.length ? 'Select investigation' : 'No cases available'}</option>{alerts.map((alert) => <option key={alert.case_id} value={alert.case_id}>{alert.case_id} · score {alert.composite_risk_score}</option>)}</select>{networkCase && <button type="button" onClick={() => { const alert = alerts.find((item) => item.case_id === networkCase.case_id); if (alert) void handleAlertClick(alert); }} className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs font-bold text-text-secondary transition hover:border-primary hover:text-primary">Open dossier <ChevronRight className="h-3.5 w-3.5" /></button>}</div></div>{networkError && <div className="mb-3 rounded-lg border border-critical/20 bg-critical/10 px-3 py-2 text-xs text-critical">{networkError}</div>}{networkLoading && <div className="mb-3 flex items-center gap-2 text-xs text-text-muted"><RefreshCw className="h-3.5 w-3.5 animate-spin" /> Loading case graph…</div>}<div className="h-[560px]"><FraudGraphViewer graphData={activeNetwork} /></div></section>}

          {activeView === 'benchmarks' && <section><div className="mb-4 flex items-end gap-3"><FileSearch className="h-5 w-5 text-primary" /><div><p className="text-[10px] font-bold uppercase tracking-widest text-text-muted">Context and provenance</p><h2 className="mt-1 text-lg font-bold text-text-primary">Official government benchmarks</h2></div></div><GovernmentBenchmarksPanel /></section>}
        </main>
      </div>
      <CaseDossierModal caseData={selectedCase} open={dossierOpen} onClose={handleCloseDossier} onActionSuccess={handleActionSuccess} />
    </div>
  );
}
