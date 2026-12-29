import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import {
  Activity, AlertCircle, AlertTriangle, ArrowRight, History, ScanLine,
  Bell, Check, ChevronDown, CircleHelp, Clock3, Database, FileSearch, GitBranch,
  Layers3, LayoutDashboard, ListFilter, LoaderCircle, Network, Pause, Plus,
  Radio, RefreshCw, Search, Server, Settings2, ShieldCheck, Sparkles, X, Boxes, FlaskConical, Target, ClipboardCheck,
} from 'lucide-react';
import {
  Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { api, isRunning, readableError } from './api';
import type { DataQuality, Dependencies, Diagnosis, EvaluationSummary, Evidence, Incident, Investigation, InvestigationSummary, MonitorSnapshot, Overview, Page, ProviderHealth, ProviderInventoryItem, Service, Signal, Usage } from './types';
import { SemanticIntegrity } from './SemanticIntegrity';
import { IncidentMemory } from './IncidentMemory';
import { Level2Workspace } from './Level2Workspace';

const navigation: { label: Page; icon: typeof LayoutDashboard; group: 'observe' | 'investigate' | 'manage' }[] = [
  { label: 'Overview', icon: LayoutDashboard, group: 'observe' },
  { label: 'Live monitor', icon: Radio, group: 'observe' },
  { label: 'Semantic Integrity', icon: ScanLine, group: 'observe' },
  { label: 'Incidents', icon: AlertTriangle, group: 'observe' },
  { label: 'Investigations', icon: Sparkles, group: 'investigate' },
  { label: 'Evidence explorer', icon: FileSearch, group: 'investigate' },
  { label: 'Dependency map', icon: Network, group: 'investigate' },
  { label: 'Agent Control Room', icon: Boxes, group: 'investigate' },
  { label: 'Incident Memory', icon: History, group: 'investigate' },
  { label: 'Simulation Lab', icon: FlaskConical, group: 'investigate' },
  { label: 'Impact Intelligence', icon: Target, group: 'investigate' },
  { label: 'Approval Center', icon: ClipboardCheck, group: 'investigate' },
  { label: 'Evaluation', icon: Activity, group: 'investigate' },
  { label: 'Demo mode', icon: Radio, group: 'observe' },
  { label: 'Connected systems', icon: Layers3, group: 'manage' },
  { label: 'Usage', icon: Activity, group: 'manage' },
  { label: 'Settings', icon: Settings2, group: 'manage' },
];

const emptyOverview: Overview = {
  mode: 'local_diagnostic', connected_systems: 0, healthy_services: 0, active_incidents: 0,
  critical_incidents: 0, services: [], signals: [], investigations: [], metric_series: [],
};

function titleCase(value?: string) {
  if (!value) return 'Unknown';
  return value.replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatTime(value?: string, style: 'short' | 'full' = 'short') {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, style === 'full'
    ? { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', second: '2-digit' }
    : { hour: 'numeric', minute: '2-digit' }).format(date);
}

function elapsed(value?: string) {
  if (!value) return '—';
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  return `${Math.floor(seconds / 3600)}h ago`;
}

function StatusPill({ value }: { value?: string }) {
  const state = (value ?? 'unknown').toLowerCase();
  const tone = state.includes('critical') || state.includes('failed') || state.includes('error') || state === 'degraded'
    ? 'danger' : ['healthy', 'resolved', 'complete', 'completed'].includes(state)
      ? 'success' : state.includes('running') || state.includes('investigating') || state === 'active'
        ? 'info' : 'neutral';
  return <span className={`pill pill-${tone}`}><span className="pill-dot" />{titleCase(value)}</span>;
}

function providerLabel(provider?: ProviderHealth | null) {
  if (provider?.state === 'live_ai') return provider.reachable === true ? 'Live AI reachable' : provider.reachable === false ? 'Provider unavailable' : 'Live AI configured · unverified';
  if (provider?.state === 'hybrid') return !provider.configured || provider.reachable === false ? 'Hybrid degraded' : provider.reachable === true ? 'Hybrid' : 'Hybrid configured · unverified';
  if (provider?.state === 'local_diagnostic') return 'Local diagnostic active';
  if (provider?.state === 'provider_unavailable') return 'Provider unavailable';
  return 'Provider status unavailable';
}

function Severity({ value }: { value?: string }) {
  const level = (value ?? 'info').toLowerCase();
  return <span className={`severity severity-${level}`}><span className="severity-dot" />{titleCase(value)}</span>;
}

function App() {
  const [page, setPage] = useState<Page>('Overview');
  const [overview, setOverview] = useState<Overview>(emptyOverview);
  const [services, setServices] = useState<Service[]>([]);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [dependencies, setDependencies] = useState<Dependencies>({ nodes: [], edges: [] });
  const [usage, setUsage] = useState<Usage | null>(null);
  const [providerHealth, setProviderHealth] = useState<ProviderHealth | null>(null);
  const [providerInventory, setProviderInventory] = useState<ProviderInventoryItem[]>([]);
  const [dataQuality, setDataQuality] = useState<DataQuality | null>(null);
  const [evaluations, setEvaluations] = useState<EvaluationSummary[]>([]);
  const [monitor, setMonitor] = useState<MonitorSnapshot | null>(null);
  const [modeChanging, setModeChanging] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [investigation, setInvestigation] = useState<Investigation | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState<string[]>([]);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [mobileNav, setMobileNav] = useState(false);

  const refresh = useCallback(async (quiet = false) => {
    if (!quiet) setRefreshing(true);
    const [
      overviewResult, servicesResult, signalsResult, incidentsResult, depsResult,
      usageResult, providerResult, monitorResult, providerInventoryResult,
      dataQualityResult, evaluationsResult,
    ] = await Promise.allSettled([
      api.overview(), api.services(), api.signals(), api.incidents(), api.dependencies(),
      api.usage(), api.provider(), api.monitor(), api.providers(),
      api.dataQuality(), api.evaluations(),
    ]);
    if (overviewResult.status === 'fulfilled') {
      setOverview(overviewResult.value);
      setApiError(null);
    } else setApiError(readableError(overviewResult.reason));
    if (servicesResult.status === 'fulfilled') setServices(servicesResult.value);
    else if (overviewResult.status === 'fulfilled') setServices(overviewResult.value.services ?? []);
    if (signalsResult.status === 'fulfilled') setSignals(signalsResult.value);
    else if (overviewResult.status === 'fulfilled') setSignals(overviewResult.value.signals ?? []);
    setIncidents(incidentsResult.status === 'fulfilled' ? incidentsResult.value : []);
    setDependencies(depsResult.status === 'fulfilled' ? depsResult.value : { nodes: [], edges: [] });
    setUsage(usageResult.status === 'fulfilled' ? usageResult.value : null);
    setProviderHealth(providerResult.status === 'fulfilled' ? providerResult.value : null);
    const sections = { services: servicesResult, signals: signalsResult, incidents: incidentsResult,
      dependencies: depsResult, usage: usageResult, provider: providerResult, monitor: monitorResult,
      inventory: providerInventoryResult, quality: dataQualityResult, evaluations: evaluationsResult };
    setUnavailable(Object.entries(sections).filter(([,result]) => result.status === 'rejected').map(([name]) => name));
    setMonitor(monitorResult.status === 'fulfilled' ? monitorResult.value : null);
    setProviderInventory(providerInventoryResult.status === 'fulfilled' ? providerInventoryResult.value : []);
    setDataQuality(dataQualityResult.status === 'fulfilled' ? dataQualityResult.value : null);
    setEvaluations(evaluationsResult.status === 'fulfilled' ? evaluationsResult.value : []);
    setLoading(false);
    setRefreshing(false);
  }, []);

  useEffect(() => {
    void refresh(true);
    const timer = window.setInterval(() => void refresh(true), 15000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    setInvestigation(null);
    setDetailError(null);
    if (!selectedId) return;
    let alive = true;
    let fallbackTimer: number | undefined;
    const stream = api.investigationStream(selectedId);
    const loadDetail = async () => {
      try {
        const detail = await api.investigation(selectedId);
        if (!alive) return;
        setInvestigation(detail);
        setDetailError(null);
        if (!isRunning(detail.status) && !['running', 'investigated', 'reviewing'].includes(detail.intelligence?.status ?? '')) {
          stream?.close();
          if (fallbackTimer) window.clearInterval(fallbackTimer);
          void refresh(true);
        } else if (!fallbackTimer) {
          fallbackTimer = window.setInterval(() => void loadDetail(), 1800);
        }
      } catch (error) {
        if (alive) setDetailError(readableError(error));
      }
    };
    void loadDetail();
    let timer: number | undefined;
    stream.onmessage = (message) => {
      try {
        const event = JSON.parse(message.data) as Investigation['events'][number];
        setInvestigation((current) => current?.id !== selectedId ? current : {
          ...current,
          events: current.events.some((item) => item.id === event.id) ? current.events : [...current.events, event],
        });
      } catch { /* The detail endpoint remains authoritative if a stream event is malformed. */ }
      if (timer) window.clearTimeout(timer);
      timer = window.setTimeout(() => void loadDetail(), 300);
    };
    stream.addEventListener('done', () => { stream?.close(); if (timer) window.clearTimeout(timer); void loadDetail(); });
    stream.onerror = () => {
      stream?.close();
      if (alive && !fallbackTimer) fallbackTimer = window.setInterval(() => void loadDetail(), 1800);
    };
    return () => { alive = false; stream?.close(); if (timer) window.clearTimeout(timer); if (fallbackTimer) window.clearInterval(fallbackTimer); };
  }, [selectedId, refresh]);

  const beginInvestigation = async (signal?: Signal, manual?: { service: string; summary: string }) => {
    setActionError(null);
    try {
      const created = await api.startInvestigation(signal ? { signal_id: signal.id } : { signal: { service: manual?.service ?? '', summary: manual?.summary ?? '', observed_at: new Date().toISOString() } });
      setSelectedId(created.id);
      setPage('Investigations');
      setManualOpen(false);
      await refresh(true);
    } catch (error) { setActionError(readableError(error)); }
  };

  const cancelInvestigation = async () => {
    if (!investigation) return;
    try { await api.cancelInvestigation(investigation.id); setInvestigation(await api.investigation(investigation.id)); }
    catch (error) { setActionError(readableError(error)); }
  };

  const downloadReport = async () => {
    if (!investigation) return;
    try {
      const report = await api.report(investigation.id);
      const content = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(content);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `nedq-${investigation.id}-report.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (error) { setActionError(readableError(error)); }
  };

  const changeMonitorMode = async (nextMode: 'manual' | 'autonomous') => {
    setModeChanging(true);
    setActionError(null);
    try { setMonitor(await api.setMonitorMode(nextMode)); }
    catch (error) { setActionError(readableError(error)); }
    finally { setModeChanging(false); }
  };

  const selectInvestigation = (item: InvestigationSummary) => {
    setSelectedId(item.id);
    setPage('Investigations');
  };

  const openSignal = (signal: Signal | Incident) => {
    void beginInvestigation(signal as Signal);
  };

  useEffect(() => { window.scrollTo(0, 0); }, [page]);

  const mode = providerHealth?.state || overview.mode || usage?.mode || 'provider_unavailable';
  const degraded = mode === 'hybrid' && (providerHealth?.configured === false || providerHealth?.reachable === false || usage?.fallback_status === 'degraded');
  const modeLabel = apiError ? 'CONNECTION ERROR' : loading ? 'CONNECTING' : degraded ? 'DEGRADED'
    : mode === 'live_ai' ? (providerHealth?.reachable === true ? 'LIVE AI' : providerHealth?.reachable === false ? 'PROVIDER UNAVAILABLE' : 'LIVE AI · UNVERIFIED')
    : mode === 'hybrid'
      ? 'HYBRID'
      : mode === 'local_diagnostic'
        ? 'LOCAL DIAGNOSTIC'
        : 'PROVIDER UNAVAILABLE';
  const filteredIncidents = useMemo(() => incidents.filter((incident) => {
    const matchesSearch = `${incident.id} ${incident.service} ${incident.summary} ${incident.domain}`.toLowerCase().includes(search.toLowerCase());
    return matchesSearch && (severityFilter === 'all' || incident.severity.toLowerCase() === severityFilter);
  }), [incidents, search, severityFilter]);

  return <div className="app-shell">
    <aside className={`sidebar ${mobileNav ? 'sidebar-open' : ''}`}>
      <div className="brand-lockup">
        <div className="brand-mark"><span /><span /><span /></div>
        <div><div className="brand-name">NEDQ</div><div className="brand-caption">INCIDENT INTELLIGENCE</div></div>
        <button className="icon-button sidebar-close" aria-label="Close navigation" onClick={() => setMobileNav(false)}><X size={17} /></button>
      </div>
      <div className="workspace-switcher"><div className="workspace-icon">N</div><div className="workspace-label"><strong>NEDQ workspace</strong><span>Incident intelligence · 2.1</span></div></div>
      <nav className="side-nav" aria-label="Main navigation">
        <span className="nav-caption">OBSERVE</span>
        {navigation.filter((item) => item.group === 'observe').map((item) => <NavItem key={item.label} {...item} active={page === item.label} onClick={() => { setPage(item.label); setMobileNav(false); }} count={item.label === 'Incidents' ? overview.active_incidents : undefined} />)}
        <span className="nav-caption nav-spaced">INVESTIGATE</span>
        {navigation.filter((item) => item.group === 'investigate').map((item) => <NavItem key={item.label} {...item} active={page === item.label} onClick={() => { setPage(item.label); setMobileNav(false); }} />)}
        <span className="nav-caption nav-spaced">CONFIGURE</span>
        {navigation.filter((item) => item.group === 'manage').map((item) => <NavItem key={item.label} {...item} active={page === item.label} onClick={() => { setPage(item.label); setMobileNav(false); }} />)}
      </nav>
      <div className="sidebar-footer">
        <div className="connection-row"><span className={`connection-dot ${apiError ? 'offline' : ''}`} /><span>{apiError ? 'Backend unavailable' : loading ? 'Connecting…' : 'Backend connected'}</span><span className="connection-detail">API</span></div>
        <div className="profile-row"><div className="avatar">SA</div><div className="profile-copy"><strong>System operator</strong><span>Read-only access</span></div><CircleHelp size={17} /></div>
      </div>
    </aside>

    <main className="main-shell">
      <header className="topbar">
        <button className="icon-button menu-button" aria-label="Open navigation" onClick={() => setMobileNav(true)}><ListFilter size={19} /></button>
        <div className="breadcrumb"><span>Workspace</span><span className="crumb-slash">/</span><strong>{page}</strong></div>
        <div className="top-actions"><div className={`mode-tag ${modeLabel === 'LIVE AI' ? 'mode-live' : ['PROVIDER UNAVAILABLE', 'DEGRADED', 'CONNECTION ERROR'].includes(modeLabel) ? 'mode-unavailable' : ''}`} title={providerHealth?.reason ?? undefined}><span className="mode-pip" />{modeLabel}</div><div className="top-divider" /><div className="top-time"><span>LOCAL TIME</span><strong>{new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(new Date())}</strong></div><button className="icon-button notification-button" aria-label="Open incidents" title="Open incidents" onClick={() => setPage('Incidents')}><Bell size={18} />{overview.active_incidents > 0 && <span />}</button></div>
      </header>
      {apiError && <div className="connection-alert"><AlertCircle size={16} /><div><strong>Unable to load live platform data</strong><span>{apiError}. Check that the NEDQ API is running, then retry.</span></div><button className="text-button" onClick={() => void refresh()}>Retry <RefreshCw size={14} /></button></div>}
      {!apiError && unavailable.length > 0 && <div className="connection-alert" role="alert"><AlertCircle size={16} /><div><strong>Some sections are unavailable</strong><span>Could not refresh {unavailable.join(', ')}. Missing data may affect displayed results.</span></div><button className="text-button" onClick={() => void refresh()}>Retry <RefreshCw size={14} /></button></div>}
      {actionError && <div className="action-error"><AlertCircle size={16} /><span>{actionError}</span><button aria-label="Dismiss error" className="icon-button" onClick={() => setActionError(null)}><X size={15} /></button></div>}
      <div className="page-content">
        {page === 'Overview' && <OverviewPage overview={overview} services={services} incidents={incidents} dataQuality={dataQuality} monitor={apiError ? null : monitor} loading={loading} onNavigate={setPage} onInvestigate={openSignal} onSelectInvestigation={selectInvestigation} />}
        {page === 'Semantic Integrity' && <SemanticIntegrity investigations={overview.investigations} onSelect={(id) => { setSelectedId(id); setPage('Evidence explorer'); }} />}
        {page === 'Incident Memory' && <IncidentMemory investigations={overview.investigations} selectedId={selectedId} onSelect={setSelectedId} />}
        {page === 'Live monitor' && <MonitorPage services={services} signals={signals} metrics={overview.metric_series} monitor={apiError ? null : monitor} providerHealth={providerHealth} modeChanging={modeChanging} loading={loading} onInvestigate={openSignal} onRefresh={() => void refresh()} onSetMode={changeMonitorMode} refreshing={refreshing} />}
        {page === 'Incidents' && <IncidentsPage incidents={filteredIncidents} search={search} setSearch={setSearch} severityFilter={severityFilter} setSeverityFilter={setSeverityFilter} loading={loading} onInvestigate={openSignal} />}
        {page === 'Investigations' && <InvestigationPage summaries={overview.investigations} investigation={investigation} selectedId={selectedId} detailError={detailError} onSelect={selectInvestigation} onCancel={cancelInvestigation} onStart={() => setManualOpen(true)} onEvidence={() => setPage('Evidence explorer')} onDownloadReport={downloadReport} />}
        {page === 'Evidence explorer' && <EvidencePage summaries={overview.investigations} detailError={detailError} investigation={investigation} selectedId={selectedId} onSelect={(item) => setSelectedId(item.id)} />}
        {page === 'Dependency map' && <DependencyPage dependencies={dependencies} loading={loading} />}
        {(page === 'Agent Control Room' || page === 'Simulation Lab' || page === 'Impact Intelligence' || page === 'Approval Center') && <Level2Workspace key={page} page={page} investigations={overview.investigations} dependencies={dependencies} selectedId={selectedId} onSelect={setSelectedId} onNavigate={setPage} />}
        {page === 'Evaluation' && <EvaluationPage reports={evaluations} loading={loading} />}
        {page === 'Demo mode' && <DemoPage monitor={apiError ? null : monitor} overview={overview} onRefresh={() => void refresh()} onSetMode={changeMonitorMode} modeChanging={modeChanging} />}
        {page === 'Connected systems' && <SystemsPage overview={overview} services={services} loading={loading} />}
        {page === 'Usage' && <UsagePage usage={usage} investigation={investigation} providerHealth={providerHealth} providerInventory={providerInventory} />}
        {page === 'Settings' && <SettingsPage mode={mode} />}
      </div>
      <footer className="app-footer"><span><ShieldCheck size={14} /> All investigations are read-only</span><span>Evidence-backed incident intelligence <span className="footer-separator">·</span> NEDQ</span></footer>
    </main>
    {manualOpen && <ManualSignalModal onClose={() => setManualOpen(false)} onSubmit={(service, summary) => void beginInvestigation(undefined, { service, summary })} />}
  </div>;
}

function NavItem({ label, icon: Icon, active, onClick, count }: { label: Page; icon: typeof LayoutDashboard; active: boolean; onClick: () => void; count?: number }) {
  return <button aria-current={active ? "page" : undefined} className={`nav-item ${active ? 'active' : ''}`} onClick={onClick}><Icon size={17} strokeWidth={active ? 2.1 : 1.8} /><span>{label}</span>{count ? <span className="nav-count">{count}</span> : null}</button>;
}

function PageHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action && <div className="heading-action">{action}</div>}</div>;
}

function PrimaryButton({ children, onClick, icon: Icon = ArrowRight }: { children: ReactNode; onClick: () => void; icon?: typeof ArrowRight }) {
  return <button className="primary-button" onClick={onClick}>{children}<Icon size={16} /></button>;
}

function OverviewPage({ overview, services, incidents, dataQuality, monitor, loading, onNavigate, onInvestigate, onSelectInvestigation }: { overview: Overview; services: Service[]; incidents: Incident[]; dataQuality: DataQuality | null; monitor: MonitorSnapshot | null; loading: boolean; onNavigate: (page: Page) => void; onInvestigate: (signal: Signal | Incident) => void; onSelectInvestigation: (item: InvestigationSummary) => void }) {
  const recent = [...(incidents.length ? incidents : overview.signals)].slice(0, 4);
  const metric = overview.metric_series ?? [];
  return <>
    <PageHeading eyebrow="PLATFORM HEALTH · LATEST SNAPSHOT" title="Platform overview" description="A clear view of your platform signals, service health, and active investigations." action={<PrimaryButton icon={Plus} onClick={() => onNavigate('Incidents')}>Review incidents</PrimaryButton>} />
    <div className="welcome-strip"><div className="welcome-icon"><Activity size={19} /></div><div><strong>{monitor?.running && !monitor.last_error ? 'Your platform is being observed' : 'Platform observation status'}</strong><span>Telemetry is read through approved connectors. Diagnosis stays grounded in retrieved evidence.</span></div><span className="welcome-live">{monitor?.running && !monitor.last_error && <span className="live-pulse" />}{monitor ? monitor.last_error ? 'Monitor error' : monitor.running ? 'Monitoring active' : 'Monitoring stopped' : 'Monitoring status unavailable'}</span></div>
    <section className="stat-grid" aria-label="Platform summary">
      <StatCard label="Connected systems" value={overview.connected_systems} icon={Layers3} note="Configured targets" accent="blue" loading={loading} />
      <StatCard label="Healthy services" value={overview.healthy_services} icon={Check} note={`of ${services.length} observed`} accent="green" loading={loading} />
      <StatCard label="Active incidents" value={overview.active_incidents} icon={AlertTriangle} note="Require attention" accent="amber" loading={loading} />
      <StatCard label="Critical incidents" value={overview.critical_incidents} icon={AlertCircle} note="Highest severity" accent="red" loading={loading} />
      <StatCard
        label="Record reconciliation"
        value={
          typeof dataQuality?.reconciliation?.difference === 'number'
            ? Math.abs(dataQuality.reconciliation.difference as number)
            : '—'
        }
        icon={Database}
        note={dataQuality?.reconciliation?.match === false ? 'Mismatch detected' : dataQuality?.reconciliation?.match === true ? 'Counts match' : 'Status unavailable'}
        accent={dataQuality?.reconciliation?.match === false ? 'red' : 'green'}
        loading={loading}
      />
    </section>
    <section className="overview-grid">
      <div className="panel metric-panel">
        <PanelHeader title="Service performance" subtitle="Latency and error rate from current telemetry" tag={monitor?.running && !monitor.last_error ? "OBSERVED" : undefined} />
        {metric.length ? <div className="chart-wrap"><div className="chart-legend"><span><i className="legend-line latency-line" />Latency (ms)</span><span><i className="legend-line error-line" />Error rate</span></div><ResponsiveContainer width="100%" height={220}><BarChart maxBarSize={36} data={metric.map((point) => ({ ...point, error_rate_percent: point.error_rate * 100 }))} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}><CartesianGrid stroke="#edf0f4" vertical={false} /><XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: '#8490a1', fontSize: 11 }} minTickGap={18} /><YAxis yAxisId="latency" tickLine={false} axisLine={false} tick={{ fill: '#8490a1', fontSize: 11 }} /><YAxis yAxisId="error" orientation="right" tickLine={false} axisLine={false} tick={{ fill: '#8490a1', fontSize: 11 }} tickFormatter={(value: number) => `${value}%`} /><Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e7ebf0', boxShadow: '0 8px 24px #23344a12', fontSize: 12 }} /><Bar yAxisId="latency" isAnimationActive={false} dataKey="latency_ms" name="Latency (ms)" fill="#356bea" radius={[4, 4, 0, 0]} /><Bar yAxisId="error" isAnimationActive={false} dataKey="error_rate_percent" name="Error rate (%)" fill="#f19c45" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div> : <EmptyState icon={Activity} title="No performance history yet" text="Metrics will appear here when the connected platform returns samples." compact />}
      </div>
      <div className="panel health-panel"><PanelHeader title="Service health" subtitle="Latest known status" action={<button className="inline-link" onClick={() => onNavigate('Live monitor')}>View all <ArrowRight size={13} /></button>} />
        {services.length ? <div className="health-list">{services.slice(0, 5).map((service) => <ServiceRow key={service.id} service={service} />)}</div> : <EmptyState icon={Server} title="No services connected" text="Connect a platform to start receiving service health data." compact />}
      </div>
      <div className="panel incident-panel"><PanelHeader title="Recent signals" subtitle="Abnormal observations from your platform" action={<button className="inline-link" onClick={() => onNavigate('Incidents')}>All incidents <ArrowRight size={13} /></button>} />
        {recent.length ? <div className="signal-list">{recent.map((incident) => <SignalRow key={incident.id} signal={incident} onInvestigate={() => onInvestigate(incident)} />)}</div> : <EmptyState icon={Check} title="No active signals" text="NEDQ has not received an abnormal signal in this view." compact />}
      </div>
      <div className="panel activity-panel"><PanelHeader title="Investigation activity" subtitle="Recent evidence reviews" action={<button className="inline-link" onClick={() => onNavigate('Investigations')}>Open workspace <ArrowRight size={13} /></button>} />
        {overview.investigations.length ? <div className="activity-list">{overview.investigations.slice(0, 4).map((item) => <button key={item.id} className="activity-item" onClick={() => onSelectInvestigation(item)}><span className={`activity-icon ${isRunning(item.status) ? 'activity-in-progress' : ''}`}>{isRunning(item.status) ? <LoaderCircle size={15} /> : <FileSearch size={15} />}</span><span className="activity-copy"><strong>{item.service ?? item.signal?.service ?? `Investigation ${item.id.slice(0, 8)}`}</strong><small>{item.root_cause ?? item.diagnosis?.root_cause ?? item.signal?.summary ?? titleCase(item.status)}</small></span><span className="activity-time">{elapsed(item.created_at)}</span></button>)}</div> : <EmptyState icon={FileSearch} title="No investigations yet" text="Start from a signal to review evidence and possible causes." compact />}
      </div>
    </section>
  </>;
}

function StatCard({ label, value, icon: Icon, note, accent, loading }: { label: string; value: number | string; icon: typeof Activity; note: string; accent: string; loading: boolean }) {
  return <div className={`stat-card stat-${accent}`}><div className="stat-top"><span>{label}</span><span className="stat-icon"><Icon size={17} /></span></div><div className="stat-value">{loading ? <span className="skeleton skeleton-number" /> : value}</div><div className="stat-note">{note}</div></div>;
}

function PanelHeader({ title, subtitle, action, tag }: { title: string; subtitle: string; action?: ReactNode; tag?: string }) {
  return <div className="panel-heading"><div><h2>{title}</h2><p>{subtitle}</p></div>{action ?? (tag ? <span className="mini-tag"><span className="mini-tag-dot" />{tag}</span> : null)}</div>;
}

function ServiceRow({ service }: { service: Service }) {
  return <div className="health-row"><span className={`service-state ${service.status.toLowerCase() === 'healthy' ? 'is-healthy' : 'is-unhealthy'}`}><Server size={15} /></span><span className="service-name"><strong>{service.name}</strong><small>{(service.error_rate * 100).toFixed(2)}% error rate</small></span><span className="health-latency">{Math.round(service.latency_ms)} <small>ms</small></span><StatusPill value={service.status} /></div>;
}

function SignalRow({ signal, onInvestigate }: { signal: Signal | Incident; onInvestigate: () => void }) {
  return <div className="signal-row"><span className="signal-symbol"><AlertTriangle size={15} /></span><div className="signal-main"><div className="signal-meta"><Severity value={signal.severity} /><span>{signal.service}</span><span className="meta-dot">·</span><span>{titleCase(signal.domain)}</span></div><strong>{signal.summary}</strong><small>{formatTime(signal.observed_at, 'full')}</small></div><button className="round-action" aria-label="Investigate signal" title="Start investigation" onClick={onInvestigate}><ArrowRight size={15} /></button></div>;
}

function EmptyState({ icon: Icon, title, text, compact = false }: { icon: typeof Activity; title: string; text: string; compact?: boolean }) {
  return <div className={`empty-state ${compact ? 'empty-compact' : ''}`}><span className="empty-icon"><Icon size={18} /></span><strong>{title}</strong><p>{text}</p></div>;
}

function MonitorPage({ services, signals, metrics, monitor, providerHealth, modeChanging, loading, onInvestigate, onRefresh, onSetMode, refreshing }: { services: Service[]; signals: Signal[]; metrics: Overview['metric_series']; monitor: MonitorSnapshot | null; providerHealth: ProviderHealth | null; modeChanging: boolean; loading: boolean; onInvestigate: (signal: Signal) => void; onRefresh: () => void; onSetMode: (mode: 'manual' | 'autonomous') => void; refreshing: boolean }) {
  return <>
    <PageHeading eyebrow="OBSERVABILITY · TELEMETRY" title="Live monitor" description="Read-only signals gathered from connected platform services." action={<div className="monitor-heading-actions">{monitor && <MonitorModeSwitch mode={monitor.mode} changing={modeChanging} onChange={onSetMode} />}<button className="secondary-button" onClick={onRefresh} disabled={refreshing}><RefreshCw size={15} className={refreshing ? 'spin' : ''} />Refresh data</button></div>} />
    <div className={`runtime-status-strip ${providerHealth?.state === 'provider_unavailable' ? 'runtime-unavailable' : ''}`}><div className="runtime-status-icon"><Sparkles size={16} /></div><div className="runtime-status-copy"><span>AI provider status</span><strong>{providerLabel(providerHealth)}</strong><small>{providerHealth?.reason ?? (providerHealth?.state === 'local_diagnostic' ? 'Local diagnostics use deterministic rules.' : 'See Usage for provider configuration and verification.')}</small></div><div className="runtime-status-meta"><span>Monitoring mode</span><strong>{monitor ? monitor.mode === 'autonomous' ? 'Autonomous investigation' : 'Manual review' : 'Unavailable'}</strong><small>{monitor ? monitor.mode === 'autonomous' ? 'Repeated signals may start bounded investigations.' : 'An operator starts investigations.' : 'Check backend connectivity.'}</small></div><div className="runtime-provider-model">{providerHealth?.provider ?? 'Unknown provider'}{providerHealth?.model ? ` · ${providerHealth.model}` : ''}</div></div>
    <div className="monitor-summary"><div><Radio size={18} /><span><strong>Monitoring stream</strong><small>Latest connector snapshots</small></span></div><div className="monitor-summary-right">{monitor?.running && !monitor.last_error && <span className="live-pulse" />}{monitor?.last_error ?? (monitor ? signals.length + ' signals received' : 'Monitor unavailable')}</div></div>
    <div className="monitor-grid"><section className="panel monitor-services"><PanelHeader title="Service availability" subtitle="Health, latency, and recent error rate" />{loading ? <div className="loading-block"><span className="spinner" />Retrieving service state…</div> : services.length ? <div className="service-table"><div className="service-table-head"><span>Service</span><span>Status</span><span>Latency</span><span>Error rate</span><span>Last updated</span></div>{services.map((service) => <div className="service-table-row" key={service.id}><span className="table-service"><span className={`tiny-state ${service.status.toLowerCase() === 'healthy' ? 'is-healthy' : 'is-unhealthy'}`} /><strong>{service.name}</strong></span><StatusPill value={service.status} /><span>{Math.round(service.latency_ms)} ms</span><span>{(service.error_rate * 100).toFixed(2)}%</span><span className="muted">{formatTime(service.updated_at, 'full')}</span></div>)}</div> : <EmptyState icon={Server} title="No service telemetry" text="A connected source has not returned service health data." />}</section>
      <section className="panel monitor-metrics"><PanelHeader title="Latency by service" subtitle="Observed service response time" />{metrics.length ? <div className="chart-wrap monitor-chart"><ResponsiveContainer width="100%" height={260}><BarChart maxBarSize={36} data={metrics} margin={{ top: 10, right: 10, left: -18, bottom: 0 }}><CartesianGrid stroke="#edf0f4" vertical={false} /><XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: '#8490a1', fontSize: 11 }} /><YAxis tickLine={false} axisLine={false} tick={{ fill: '#8490a1', fontSize: 11 }} /><Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #e7ebf0', fontSize: 12 }} /><Bar isAnimationActive={false} dataKey="latency_ms" name="Latency (ms)" fill="#356bea" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div> : <EmptyState icon={Activity} title="Metrics unavailable" text="The connected platform has not supplied latency samples." compact />}</section>
      <section className="panel monitor-signals"><PanelHeader title="Incoming signals" subtitle="Investigate observations with a clear next step" />{signals.length ? <div className="signal-list">{signals.map((signal) => <SignalRow key={signal.id} signal={signal} onInvestigate={() => onInvestigate(signal)} />)}</div> : <EmptyState icon={Check} title="No abnormal signals" text="No signal has been reported by the connector." compact />}</section>
    </div>
  </>;
}

function MonitorModeSwitch({ mode, changing, onChange }: { mode: 'manual' | 'autonomous'; changing: boolean; onChange: (mode: 'manual' | 'autonomous') => void }) {
  return <div className="monitor-mode-control" role="group" aria-label="Monitoring mode">
    <span>Investigation mode</span>
    <div className="mode-segmented">
      <button className={mode === 'manual' ? 'selected' : ''} disabled={changing} onClick={() => onChange('manual')} aria-pressed={mode === 'manual'}>Manual</button>
      <button className={mode === 'autonomous' ? 'selected' : ''} disabled={changing} onClick={() => onChange('autonomous')} aria-pressed={mode === 'autonomous'}>Autonomous</button>
    </div>
    {changing && <span className="mode-changing"><span className="spinner" /></span>}
  </div>;
}

function IncidentsPage({ incidents, search, setSearch, severityFilter, setSeverityFilter, loading, onInvestigate }: { incidents: Incident[]; search: string; setSearch: (value: string) => void; severityFilter: string; setSeverityFilter: (value: string) => void; loading: boolean; onInvestigate: (signal: Incident) => void }) {
  return <>
    <PageHeading eyebrow="DETECTION · TRIAGE" title="Incidents" description="Abnormal signals detected across your connected systems." action={<div className="incident-total">{incidents.length} observed</div>} />
    <section className="panel incident-table-panel"><div className="table-toolbar"><div className="table-toolbar-title"><h2>Incident signals</h2><span>{incidents.length} total</span></div><div className="table-controls"><label className="search-box"><Search size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search incidents" aria-label="Search incidents" /></label><label className="filter-select"><ListFilter size={15} /><select aria-label="Filter by severity" value={severityFilter} onChange={(event) => setSeverityFilter(event.target.value)}><option value="all">All severities</option><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option><option value="info">Info</option></select><ChevronDown size={13} /></label></div></div>
      {loading ? <div className="loading-block"><span className="spinner" />Loading incidents…</div> : incidents.length ? <div className="incident-table-scroll"><table className="incident-table"><thead><tr><th>Incident</th><th>Severity</th><th>Service</th><th>Failure domain</th><th>Status</th><th>Detected</th><th>Confidence</th><th /></tr></thead><tbody>{incidents.map((incident) => <tr key={incident.id}><td><span className="incident-id">{incident.id}</span><strong>{incident.summary}</strong></td><td><Severity value={incident.severity} /></td><td>{incident.service}</td><td>{titleCase(incident.domain)}</td><td><StatusPill value={incident.status} /></td><td>{formatTime(incident.observed_at, 'full')}</td><td>{incident.confidence == null ? '—' : `${Math.round(incident.confidence * 100)}%`}</td><td><button className="table-action" onClick={() => onInvestigate(incident)}>Investigate <ArrowRight size={14} /></button></td></tr>)}</tbody></table></div> : <EmptyState icon={Check} title={search || severityFilter !== 'all' ? 'No matching incidents' : 'No incidents detected'} text={search || severityFilter !== 'all' ? 'Try a different search or severity filter.' : 'NEDQ has not received abnormal signals from connected systems.'} />}
    </section>
    <div className="footnote"><ShieldCheck size={15} /><span>Incident signals are observations. Start an investigation to collect independent evidence and test possible causes.</span></div>
  </>;
}

function InvestigationPage({ summaries, investigation, selectedId, detailError, onSelect, onCancel, onStart, onEvidence, onDownloadReport }: { summaries: InvestigationSummary[]; investigation: Investigation | null; selectedId: string | null; detailError: string | null; onSelect: (item: InvestigationSummary) => void; onCancel: () => void; onStart: () => void; onEvidence: () => void; onDownloadReport: () => void }) {
  const running = investigation ? isRunning(investigation.status) || ['running','investigated','reviewing'].includes(investigation.intelligence?.status ?? '') : false;
  const inconclusive = investigation?.status !== 'completed' || !['high', 'medium'].includes(investigation?.diagnosis?.confidence_band ?? '');
  return <>
    <PageHeading eyebrow="EVIDENCE REVIEW · WORKSPACE" title="Investigation" description="Follow the investigation as it tests explanations against retrieved evidence." action={<div className="investigation-heading-actions">{investigation && !running && <button className="secondary-button" onClick={onDownloadReport}><FileSearch size={14} />Download report</button>}{running ? <button className="secondary-button danger-button" onClick={onCancel}><Pause size={15} />Cancel investigation</button> : <PrimaryButton icon={Plus} onClick={onStart}>Start investigation</PrimaryButton>}</div>} />
    {!investigation && !selectedId && <div className="panel investigation-empty"><span className="empty-icon big"><Sparkles size={21} /></span><h2>Start with an abnormal signal</h2><p>Choose a signal from Incidents or submit an observation to begin a bounded investigation.</p><div className="empty-actions"><PrimaryButton icon={AlertTriangle} onClick={onStart}>Submit a signal</PrimaryButton></div>{summaries.length > 0 && <div className="recent-investigations"><h3>Recent investigations</h3>{summaries.slice(0, 5).map((item) => <button key={item.id} className="recent-investigation-item" onClick={() => onSelect(item)}><span className="recent-investigation-symbol"><FileSearch size={15} /></span><span><strong>{item.service ?? item.signal?.service ?? `Investigation ${item.id.slice(0, 8)}`}</strong><small>{item.root_cause ?? item.diagnosis?.root_cause ?? item.signal?.summary ?? titleCase(item.status)}</small></span><StatusPill value={item.status} /><ArrowRight size={15} /></button>)}</div>}</div>}
    {selectedId && detailError && <div className="panel detail-error"><AlertCircle size={20} /><div><strong>Could not retrieve investigation</strong><span>{detailError}</span></div></div>}
    {selectedId && !investigation && !detailError && <div className="panel investigation-loading"><span className="spinner" /><span>Loading investigation evidence…</span></div>}
    {investigation && <>
      <div className="investigation-banner"><div className="inv-banner-icon"><Sparkles size={18} /></div><div className="inv-banner-main"><div className="inv-banner-heading"><span className="inv-id">{investigation.id}</span><StatusPill value={investigation.status} /><span className="mode-subtle">{investigation.mode === 'live_ai' ? 'Live AI' : investigation.mode === 'hybrid' ? 'Hybrid evidence engine' : investigation.mode === 'provider_unavailable' ? 'Provider unavailable' : 'Local diagnostic'}</span>{investigation.fallback_status === 'degraded' && <span className="mode-subtle">Degraded · local evidence retained</span>}</div><strong>{investigation.signal?.summary ?? 'Investigation in progress'}</strong><span>{investigation.signal?.service ?? 'Service not specified'} <span className="meta-dot">·</span> Started {formatTime(investigation.created_at, 'full')}</span></div><div className="inv-banner-stats"><div><span>TOOL CALLS</span><strong>{investigation.tool_calls}</strong></div><div><span>LLM CALLS</span><strong>{investigation.llm_calls ?? investigation.token_usage.requests ?? 0}</strong></div><div><span>EVIDENCE</span><strong>{investigation.evidence.length}</strong></div><div><span>LATENCY</span><strong>{investigation.duration_seconds == null ? 'Unavailable' : `${investigation.duration_seconds.toFixed(2)}s`}</strong></div><button className="secondary-button compact-button" onClick={onEvidence}><FileSearch size={14} />Evidence</button></div></div>
      <div className="investigation-layout">
        <div className="investigation-main-column">
          <section className={'panel diagnosis-panel' + (inconclusive ? ' inconclusive' : '')}>
            <PanelHeader
              title="Current diagnosis"
              subtitle="Claims below reference evidence collected in this investigation"
              action={investigation.diagnosis && (
                <span className="confidence-score">
                  <span>Confidence</span>
                  <strong>{investigation.diagnosis.confidence == null ? titleCase(investigation.diagnosis.confidence_band) : `${Math.round(investigation.diagnosis.confidence * 100)}%`}</strong>
                </span>
              )}
            />
            {investigation.diagnosis ? (
              <>
                <div className="diagnosis-content">
                  <div className="diagnosis-mark">{inconclusive ? <CircleHelp size={17} /> : <Check size={17} />}</div>
                  <div>
                    <span className="diagnosis-label">{inconclusive ? 'EVIDENCE GAP' : 'ROOT CAUSE ASSESSMENT'}</span>
                    <h3>{investigation.diagnosis.root_cause}</h3>
                    <p>Affected services: {investigation.diagnosis.affected_services.length ? investigation.diagnosis.affected_services.join(', ') : 'Not established'}</p>
                    {investigation.diagnosis.explanation && <p className="diagnosis-explanation">{investigation.diagnosis.explanation}</p>}
                  </div>
                </div>
                <CausalChainView chain={investigation.diagnosis.causal_chain ?? []} evidence={investigation.evidence} />
                <EvidenceReferences ids={investigation.diagnosis.supporting_evidence_ids} evidence={investigation.evidence} title="Supporting evidence" />
                <EvidenceReferences ids={investigation.diagnosis.contradicting_evidence_ids} evidence={investigation.evidence} title="Conflicts and contradicting evidence" emptyText="No contradicting evidence was retrieved." />
                <InfoList title="Missing information" items={investigation.diagnosis.missing_information} empty="No missing information reported." />
                <div className="remediation-panel">
                  <div className="remediation-heading"><ShieldCheck size={15} /><strong>Recommended next actions</strong></div>
                  {recommendedActions(investigation.diagnosis).map((action, index) => (
                    <div className="remediation-action" key={`${action}-${index}`}><span>{index + 1}</span><p>{action}</p></div>
                  ))}
                </div>
              </>
            ) : (
              <div className="diagnosis-pending">
                <div className="pending-orbit"><Sparkles size={19} /></div>
                <strong>{running ? 'Testing possible causes' : 'No diagnosis was established'}</strong>
                <p>{running ? 'Evidence collection is ongoing. Claims will appear here after they can be tied to retrieved observations.' : 'The investigation completed without a supported root cause.'}</p>
                {running && <span className="progress-caption"><LoaderCircle size={13} />Working through registered read-only tools</span>}
              </div>
            )}
          </section>
          <section className="panel hypotheses-panel"><PanelHeader title="Working hypotheses" subtitle="Possible explanations tracked against collected evidence" />{investigation.hypotheses.length ? <div className="hypothesis-list">{investigation.hypotheses.map((hypothesis) => { const supportIds = hypothesis.supporting_evidence_ids ?? hypothesis.evidence_ids ?? []; const conflictIds = hypothesis.contradicting_evidence_ids ?? []; return <div className="hypothesis-card" key={hypothesis.id}><span className={`hypothesis-icon ${hypothesis.status.toLowerCase().includes('contrad') ? 'hypothesis-rejected' : ''}`}>{hypothesis.status.toLowerCase().includes('contrad') ? <X size={15} /> : <GitBranch size={15} />}</span><div className="hypothesis-copy"><strong>{hypothesis.claim}</strong><div><StatusPill value={hypothesis.status} /><span className="hypothesis-confidence">{hypothesis.confidence == null ? 'Confidence unavailable' : `${Math.round(hypothesis.confidence * 100)}% confidence`}</span></div><span className="hypothesis-evidence-counts">{supportIds.length} supporting · {conflictIds.length} contradicting</span></div><div className="hypothesis-refs">{supportIds.length + conflictIds.length} evidence</div></div>; })}</div> : <EmptyState icon={GitBranch} title="No hypotheses recorded" text="Hypotheses will appear as the investigation develops candidate causes." compact />}</section>
        </div>
        <aside className="investigation-side-column">
          <section className="panel timeline-panel"><PanelHeader title="Activity timeline" subtitle="Auditable investigation events" tag={running ? 'UPDATING' : undefined} />{investigation.events.length ? <div className="timeline-list">{investigation.events.map((event, index) => <div className="timeline-event" key={event.id}><span className={`timeline-marker ${index === 0 ? 'timeline-marker-current' : ''}`}>{event.kind.toLowerCase().includes('tool') ? <Database size={12} /> : <span />}</span><div className="timeline-copy"><div className="timeline-event-head"><span>{titleCase(event.kind)}</span><time>{formatTime(event.created_at)}</time></div><p>{event.message}</p>{event.evidence_id && <span className="timeline-evidence">Evidence {event.evidence_id}</span>}</div></div>)}</div> : <EmptyState icon={Clock3} title="Waiting for activity" text="Workflow updates will appear here as they are recorded." compact />}</section>
          <section className="panel investigation-meta"><PanelHeader title="Investigation scope" subtitle="Observed input and budget usage" />{investigation.signal ? <div className="scope-list"><div><span>Service</span><strong>{investigation.signal.service}</strong></div><div><span>Failure domain</span><strong>{titleCase(investigation.signal.domain)}</strong></div><div><span>Signal time</span><strong>{formatTime(investigation.signal.observed_at, 'full')}</strong></div><div><span>Mode</span><strong>{investigation.mode === 'live_ai' ? 'Live AI' : investigation.mode === 'hybrid' ? 'Hybrid evidence engine' : investigation.mode === 'provider_unavailable' ? 'Provider unavailable' : 'Local diagnostic'}</strong></div><div><span>Fallback</span><strong>{titleCase(investigation.fallback_status ?? 'inactive')}</strong></div><div><span>Model tokens</span><strong>{investigation.token_usage.input == null && investigation.token_usage.output == null ? 'Unavailable' : (investigation.token_usage.input ?? 0) + (investigation.token_usage.output ?? 0)}</strong></div><div><span>LLM calls</span><strong>{investigation.llm_calls ?? (running ? 'Updating' : investigation.token_usage.requests ?? 'Unavailable')}</strong></div></div> : <p className="empty-inline">Signal context was not included in this response.</p>}</section>
        </aside>
      </div>
    </>}
  </>;
}

function recommendedActions(diagnosis: Diagnosis | undefined): string[] {
  if (!diagnosis) return [];
  const actions: string[] = [];
  if (diagnosis.missing_information.length) {
    actions.push(`Review these evidence gaps. ${diagnosis.missing_information.join(' ')}`);
  }
  if (diagnosis.supporting_evidence_ids.length) {
    actions.push('Verify the supported diagnosis against the linked evidence and recent deployment or configuration changes.');
  }
  if (diagnosis.root_cause.toLowerCase().includes('insufficient') || !diagnosis.supporting_evidence_ids.length) {
    actions.unshift('Do not execute remediation. Continue read-only observation and retain this result as uncertain.');
  } else {
    actions.push('Review the evidence and approval package before planning any changes. NEDQ cannot execute remediation.');
  }
  return actions;
}

function EvidenceReferences({ ids, evidence, title, emptyText }: { ids: string[]; evidence: Evidence[]; title: string; emptyText?: string }) {
  const entries = ids.map((id) => evidence.find((item) => item.id === id)).filter((item): item is Evidence => Boolean(item));
  return <div className="evidence-references"><div className="evidence-ref-title">{title}<span>{entries.length}</span></div>{entries.length ? entries.map((item) => <div className="evidence-ref" key={item.id}><span className="evidence-ref-id">{item.id}</span><div><strong>{item.summary}</strong><small>{item.source} <span className="meta-dot">·</span> {formatTime(item.retrieved_at, 'full')}</small></div></div>) : <p className="evidence-ref-empty">{emptyText ?? 'No linked evidence was returned for this claim.'}</p>}</div>;
}

function CausalChainView({ chain, evidence }: { chain: NonNullable<Investigation['diagnosis']>['causal_chain']; evidence: Evidence[] }) {
  if (!chain?.length) return <div className="causal-chain-empty">The investigation did not return a causal chain.</div>;
  return <div className="causal-chain"><div className="causal-chain-heading">Causal chain <span>{chain.length} links</span></div>{chain.map((link, index) => <div className="causal-link" key={`${index}-${link.step}-${link.claim}`}><span className={`causal-step-marker causal-${link.status}`}><span>{index + 1}</span></span><div className="causal-link-copy"><div><span className="causal-step-kind">{titleCase(link.step)}</span><StatusPill value={link.status} /></div><strong>{link.claim}</strong>{link.evidence_ids.length ? <div className="causal-evidence">{link.evidence_ids.map((id) => { const item = evidence.find((entry) => entry.id === id); return <span key={id} title={item?.summary ?? 'Evidence reference'}>{id}</span>; })}</div> : <span className="causal-no-evidence">No evidence reference attached</span>}</div></div>)}</div>;
}

function InfoList({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return <div className="info-list"><div className="evidence-ref-title">{title}</div>{items.length ? items.map((item, index) => <div className="info-item" key={`${item}-${index}`}><span className="info-bullet" />{item}</div>) : <p className="evidence-ref-empty">{empty}</p>}</div>;
}

function EvidencePage({ summaries, investigation, selectedId, onSelect, detailError }: { detailError: string | null; summaries: InvestigationSummary[]; investigation: Investigation | null; selectedId: string | null; onSelect: (item: InvestigationSummary) => void }) {
  const [filter, setFilter] = useState('');
  const evidence = (investigation?.evidence ?? []).filter((item) => `${item.id} ${item.source} ${item.kind} ${item.summary}`.toLowerCase().includes(filter.toLowerCase()));
  return <>
    <PageHeading eyebrow="TRACEABILITY · AUDIT" title="Evidence explorer" description="Inspect sanitized observations retrieved by registered investigation tools." action={<span className="read-only-tag"><ShieldCheck size={15} />Sanitized, read-only</span>} />
    <div className="evidence-toolbar panel"><div className="evidence-select-wrap"><label htmlFor="evidence-investigation">Investigation</label><div className="evidence-select"><select id="evidence-investigation" value={selectedId ?? ''} onChange={(event) => { const item = summaries.find((summary) => summary.id === event.target.value); if (item) onSelect(item); }}><option value="" disabled>Select an investigation</option>{summaries.map((item) => <option value={item.id} key={item.id}>{item.service ?? item.signal?.service ?? item.id} · {formatTime(item.created_at, 'full')}</option>)}</select><ChevronDown size={14} /></div></div><label className="search-box evidence-search"><Search size={15} /><input value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="Filter evidence" aria-label="Filter evidence" /></label><div className="evidence-count">{selectedId && investigation?.id !== selectedId ? '—' : evidence.length} evidence items</div></div>
    {selectedId && detailError ? <div role="alert" className="l2-error">{detailError}</div>
      : selectedId && investigation?.id !== selectedId ? <div className="loading-block"><span className="spinner" />Loading scoped evidence…</div>
      : investigation ? evidence.length ? <div className="evidence-grid">{evidence.map((item) => <EvidenceCard key={item.id} item={item} />)}</div> : <div className="panel evidence-empty"><EmptyState icon={FileSearch} title="No matching evidence" text="This investigation has not returned evidence matching the current filter." /></div> : <div className="panel evidence-empty"><EmptyState icon={FileSearch} title="Choose an investigation" text="Evidence is shown only after it has been retrieved by an investigation." /></div>}
  </>;
}

function EvidenceCard({ item }: { item: Evidence }) {
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(`${item.id}\n${item.source}\n${item.summary}`);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch { setCopied(false); }
  };
  return <article className="panel evidence-card"><div className="evidence-card-top"><div className="evidence-type-icon"><Database size={16} /></div><div className="evidence-source"><strong>{item.source}</strong><span>{titleCase(item.kind)}</span></div><span className="evidence-card-id">{item.id}</span></div><p>{item.summary}</p><div className="evidence-card-foot"><span><Clock3 size={13} />Retrieved {formatTime(item.retrieved_at, 'full')}</span><span className="evidence-relationships">Supports {item.supports.length} {item.supports.length === 1 ? 'hypothesis' : 'hypotheses'}</span></div>{item.raw && <><button className="evidence-expand" onClick={() => setExpanded(!expanded)}>{expanded ? 'Hide sanitized payload' : 'View sanitized payload'}<ChevronDown size={13} className={expanded ? 'rotate' : ''} /></button>{expanded && <pre className="evidence-raw">{JSON.stringify(item.raw, null, 2)}</pre>}</>}<button className="evidence-copy" aria-label={copied ? 'Evidence copied' : 'Copy sanitized evidence summary'} title={copied ? 'Copied' : 'Copy sanitized evidence summary'} onClick={() => void copy()}>{copied ? <Check size={14} /> : <FileSearch size={14} />}</button></article>;
}

function DependencyPage({ dependencies, loading }: { dependencies: Dependencies; loading: boolean }) {
  return <>
    <PageHeading eyebrow="TOPOLOGY · IMPACT" title="Dependency map" description="Service relationships returned by the connected platform." action={<span className="read-only-tag"><Network size={15} />{dependencies.nodes.length} services · {dependencies.edges.length} relationships</span>} />
    <section className="panel dependency-panel"><PanelHeader title="Service topology" subtitle="Arrows show observed dependency direction" />{loading ? <div className="loading-block"><span className="spinner" />Loading dependency graph…</div> : dependencies.nodes.length ? <DependencyGraph dependencies={dependencies} /> : <EmptyState icon={Network} title="No dependency data" text="The connected platform has not returned service relationships." />}</section>
    {dependencies.edges.length > 0 && <section className="panel dependency-edges"><PanelHeader title="Observed relationships" subtitle="Source depends on target" />{dependencies.edges.map((edge, index) => <div className="dependency-edge-row" key={`${edge.source}-${edge.target}-${index}`}><span>{dependencies.nodes.find((node) => node.id === edge.source)?.label ?? edge.source}</span><ArrowRight size={15} /><span>{dependencies.nodes.find((node) => node.id === edge.target)?.label ?? edge.target}</span></div>)}</section>}
  </>;
}

function DependencyGraph({ dependencies }: { dependencies: Dependencies }) {
  const [selected, setSelected] = useState<string | null>(null);
  return <div className="dependency-canvas"><div className="dependency-legend"><span><i className="legend-node healthy-node" />Healthy</span><span><i className="legend-node degraded-node" />Needs attention</span><span>Connected by observed dependency</span></div><div className="dependency-graph-grid">{dependencies.nodes.map((node) => <button key={node.id} className={`dependency-node ${node.status.toLowerCase() === 'healthy' ? 'dependency-healthy' : 'dependency-degraded'} ${selected === node.id ? 'dependency-selected' : ''}`} onClick={() => setSelected(selected === node.id ? null : node.id)}><span className="dependency-node-icon"><Server size={17} /></span><span><strong>{node.label}</strong><small>{node.id}</small></span><StatusPill value={node.status} />{selected === node.id && <span className="node-selection">Selected service</span>}</button>)}</div><div className="dependency-relationship-list">{dependencies.edges.map((edge, index) => <div className="dependency-connector" key={`${edge.source}-${edge.target}-${index}`}><span>{dependencies.nodes.find((node) => node.id === edge.source)?.label ?? edge.source}</span><span className="connector-line"><i /></span><ArrowRight size={14} /><span>{dependencies.nodes.find((node) => node.id === edge.target)?.label ?? edge.target}</span></div>)}</div></div>;
}

function SystemsPage({ overview, services, loading }: { overview: Overview; services: Service[]; loading: boolean }) {
  return <>
    <PageHeading eyebrow="INTEGRATIONS · CONNECTIVITY" title="Connected systems" description="Targets currently visible through the configured NEDQ read-only connector." action={<span className="read-only-tag"><ShieldCheck size={15} />Read-only connections</span>} />
    <div className="system-summary-grid"><div className="panel system-summary-card"><span className="system-summary-icon"><Layers3 size={17} /></span><div><span>Configured systems</span><strong>{overview.connected_systems}</strong></div></div><div className="panel system-summary-card"><span className="system-summary-icon green"><Check size={17} /></span><div><span>Healthy services</span><strong>{overview.healthy_services} <small>of {services.length}</small></strong></div></div><div className="panel system-summary-card"><span className="system-summary-icon blue"><Radio size={17} /></span><div><span>AI runtime</span><strong>{overview.mode === 'live_ai' ? 'Live AI' : overview.mode === 'hybrid' ? 'Hybrid' : overview.mode === 'provider_unavailable' ? 'Unavailable' : 'Local diagnostic'}</strong></div></div></div>
    <section className="panel systems-panel"><PanelHeader title="Observed services" subtitle="Service state from the latest platform retrieval" />{loading ? <div className="loading-block"><span className="spinner" />Loading systems…</div> : services.length ? services.map((service) => <div className="connected-service-row" key={service.id}><div className="connected-service-icon"><Server size={16} /></div><div className="connected-service-copy"><strong>{service.name}</strong><small>Service ID · {service.id}</small></div><span className="system-updated">Updated {formatTime(service.updated_at, 'full')}</span><StatusPill value={service.status} /></div>) : <EmptyState icon={Layers3} title="No connected services" text="The NEDQ backend has not returned any service targets." />}</section>
    <div className="security-note"><ShieldCheck size={17} /><div><strong>Connection boundary</strong><span>Investigations use approved, read-only interfaces. Credentials are not shown in this workspace.</span></div></div>
  </>;
}

function EvaluationPage({ reports, loading }: { reports: EvaluationSummary[]; loading: boolean }) {
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const selectReport = async (name: string) => {
    setSelected(name);
    setError(null);
    try { setDetail(await api.evaluation(name)); }
    catch (err) { setError(readableError(err)); setDetail(null); }
  };
  const comparison = reports.find((report) => report.name === 'hybrid-fresh-comparison');
  const metrics = comparison?.metrics as Record<string, unknown> | undefined;
  const modeRows = metrics?.modes as Record<string, Record<string, unknown>> | undefined;
  return <>
    <PageHeading eyebrow="MEASURE · ARCHIVE" title="Evaluation" description="Saved runs include synthetic fixtures and local HTTP tests. Inspect each report for its scope and limitations." action={<span className="read-only-tag"><ShieldCheck size={15} />Saved reports only</span>} />
    {loading ? <div className="panel loading-block"><span className="spinner" />Loading evaluation reports…</div> : <>
      {comparison && modeRows && <section className="evaluation-comparison panel"><PanelHeader title="Frozen hybrid comparison" subtitle={`Engine ${comparison.engine_commit ?? 'unknown'} · ${comparison.scenario_count ?? '—'} scenarios`} />
        <div className="evaluation-mode-grid">{Object.entries(modeRows).map(([mode, values]) => <div className="evaluation-mode-card" key={mode}><div><strong>{titleCase(mode)}</strong><StatusPill value="Historical" /></div><dl><div><dt>Detection</dt><dd>{typeof values.detection_accuracy === 'number' ? `${(values.detection_accuracy * 100).toFixed(1)}%` : '—'}</dd></div><div><dt>Root cause</dt><dd>{typeof values.root_cause_accuracy === 'number' ? `${(values.root_cause_accuracy * 100).toFixed(1)}%` : '—'}</dd></div><div><dt>Evidence validity</dt><dd>{typeof values.evidence_validity_rate === 'number' ? `${(values.evidence_validity_rate * 100).toFixed(1)}%` : '—'}</dd></div><div><dt>Mean latency</dt><dd>{typeof values.mean_latency_seconds === 'number' ? `${values.mean_latency_seconds.toFixed(3)}s` : '—'}</dd></div></dl></div>)}</div>
      </section>}
      <section className="panel evaluation-list"><PanelHeader title="Saved reports" subtitle={`${reports.length} report files available`} />{reports.length ? <div className="evaluation-table">{reports.map((report) => <button key={report.name} className={`evaluation-row ${selected === report.name ? 'selected' : ''}`} onClick={() => void selectReport(report.name)}><span className="evaluation-name"><strong>{report.name}</strong><small>{report.engine_tag ?? 'No engine tag'}</small></span><span>{typeof report.scenario_count === 'number' ? `${report.scenario_count} scenarios` : 'Scenario count unavailable'}</span><span>{formatTime(report.generated_at ?? undefined, 'full')}</span><StatusPill value={report.status} /><ArrowRight size={14} /></button>)}</div> : <EmptyState icon={FileSearch} title="No reports available" text="Executed reports will appear here when JSON files are present in evaluation/reports." compact />}</section>
      {error && <div className="action-error"><AlertCircle size={16} /><span>{error}</span></div>}
      {detail && <section className="panel evaluation-detail"><PanelHeader title={selected ?? 'Report detail'} subtitle="Saved execution record" /><pre>{JSON.stringify(detail, null, 2)}</pre></section>}
    </>}
  </>;
}

function DemoPage({ monitor, overview, onRefresh, onSetMode, modeChanging }: { monitor: MonitorSnapshot | null; overview: Overview; onRefresh: () => void; onSetMode: (mode: 'manual' | 'autonomous') => void; modeChanging: boolean }) {
  const [copied, setCopied] = useState<string | null>(null);
  const copy = async (value: string, label: string) => {
    try { await navigator.clipboard.writeText(value); setCopied(label); window.setTimeout(() => setCopied(null), 1600); } catch { /* Clipboard access may be unavailable in non-secure contexts. */ }
  };
  const controller = window.location.port === '15174' ? 'http://127.0.0.1:18122' : window.location.port === '15173' ? 'http://127.0.0.1:18101' : 'http://127.0.0.1:8101';
  const commands = {
    reset: 'curl -sS -X POST ' + controller + '/control/reset -H "X-Control-Token: $REFERENCE_CONTROL_TOKEN" -H \'Content-Type: application/json\' -d \'{"confirm":true}\'',
    silentLoss: 'curl -sS -X POST ' + controller + '/control/fault -H "X-Control-Token: $REFERENCE_CONTROL_TOKEN" -H \'Content-Type: application/json\' -d \'{"name":"missing_records","options":{"ratio":0.31}}\'' ,
    wrongFilter: 'curl -sS -X POST ' + controller + '/control/fault -H "X-Control-Token: $REFERENCE_CONTROL_TOKEN" -H \'Content-Type: application/json\' -d \'{"name":"incorrect_filter","options":{"excluded_region":"west"}}\'',
  };
  return <>
    <PageHeading eyebrow="SIMULATION · SEPARATE CONTROLLER" title="Hackathon demo" description="The demo uses a synthetic reference platform. Fault mutation is intentionally performed outside NEDQ." action={<span className="read-only-tag"><ShieldCheck size={15} />Simulation</span>} />
    <div className="demo-warning"><AlertTriangle size={18} /><div><strong>Controlled synthetic environment</strong><span>Use the separate Blind Challenge Console at {controller} to generate a test. Keep the operator token in the controller. Freeze the diagnosis before revealing the answer.</span></div></div>
    <div className="demo-grid"><section className="panel demo-status"><PanelHeader title="Demo readiness" subtitle="Live state of the local reference platform" /><div className="demo-status-list"><div><span>Reference connected</span><strong>{overview.connected_systems > 0 ? 'Yes' : 'No'}</strong></div><div><span>Active signals</span><strong>{overview.active_incidents}</strong></div><div><span>Monitoring</span><strong>{monitor ? monitor.mode === 'autonomous' ? 'Autonomous' : 'Manual' : 'Unavailable'}</strong></div><div><span>Monitor checks</span><strong>{monitor?.check_count ?? 'Unavailable'}</strong></div><div><span>Last monitor error</span><strong>{monitor ? monitor.last_error ?? 'None' : 'Unavailable'}</strong></div></div><div className="demo-actions">{monitor && <MonitorModeSwitch mode={monitor.mode} changing={modeChanging} onChange={onSetMode} />}<button className="secondary-button" onClick={onRefresh}><RefreshCw size={14} />Refresh live state</button></div></section>
      <section className="panel demo-script"><PanelHeader title="Five-minute demo script" subtitle="The copied commands require REFERENCE_CONTROL_TOKEN in your terminal." /><ol className="demo-timeline"><li><span>01</span><div><strong>Healthy baseline</strong><p>Reset the fixture and show healthy services and reconciliation.</p><button className="copy-command" onClick={() => void copy(commands.reset, 'reset')}>{copied === 'reset' ? 'Copied' : 'Copy reset command'}<Check size={13} /></button></div></li><li><span>02</span><div><strong>Silent data loss</strong><p>Apply missing-record fault while service health remains green.</p><button className="copy-command" onClick={() => void copy(commands.silentLoss, 'silent')}>{copied === 'silent' ? 'Copied' : 'Copy fault command'}<Check size={13} /></button></div></li><li><span>03</span><div><strong>Investigate evidence</strong><p>Open Incidents, start the reconciliation investigation, and follow evidence links.</p></div></li><li><span>04</span><div><strong>Recovery</strong><p>Reset the fixture and show active signals clear after the monitoring interval.</p></div></li></ol></section>
      <section className="panel demo-faults"><PanelHeader title="Additional controlled faults" subtitle="Run only through the separate local controller" /><div className="demo-command-list"><button onClick={() => void copy(commands.wrongFilter, 'filter')}><span>Silent incorrect filter</span><small>{copied === 'filter' ? 'Copied to clipboard' : 'Copy controller command'}</small><ArrowRight size={14} /></button></div></section>
    </div>
  </>;
}

function UsagePage({ usage, investigation, providerHealth, providerInventory }: { usage: Usage | null; investigation: Investigation | null; providerHealth: ProviderHealth | null; providerInventory: ProviderInventoryItem[] }) {
  const current = usage;
  const runtimeLabel = !current ? 'Unavailable' : current.mode === 'hybrid'
    ? 'Hybrid'
    : current?.mode === 'live_ai'
      ? 'Live AI'
      : current?.mode === 'provider_unavailable'
        ? 'Provider unavailable'
        : 'Local diagnostic';
  return <>
    <PageHeading eyebrow="TRANSPARENCY · ACCOUNTING" title="Usage" description="Provider and tool usage reported by NEDQ. Unavailable values remain clearly marked." action={<span className="read-only-tag"><Activity size={15} />Usage reporting</span>} />
    <div className="usage-summary-grid"><UsageCard label="Provider" value={providerHealth?.provider ? titleCase(providerHealth.provider) : current?.provider ? titleCase(current.provider) : 'Unavailable'} note={providerLabel(providerHealth)} icon={Sparkles} /><UsageCard label="Model" value={providerHealth?.model ?? current?.model ?? 'Unavailable'} note={providerHealth?.reachable === true ? 'Provider reports reachable' : providerHealth?.reachable === false ? 'Provider reports unavailable' : 'Reachability not checked'} icon={Layers3} /><UsageCard label="Tool calls" value={current?.tool_calls ?? investigation?.tool_calls ?? 'Unavailable'} note="Registered read-only tools" icon={Database} /></div>
    <section className="panel provider-inventory"><PanelHeader title="AI provider availability" subtitle="Configured modes are reported by the backend" /><div className="provider-grid">{providerInventory.map((item) => <div className="provider-card" key={item.mode}><div className="provider-card-head"><strong>{item.label}</strong><StatusPill value={item.active ? 'Selected' : item.configured ? 'Configured' : 'Unavailable'} /></div><div className="provider-card-meta"><span>{item.model ?? 'No model configured'}</span><span>{item.reachable === true ? 'Reachability verified' : item.reachable === false ? 'Unavailable' : 'Not live-checked'}</span></div>{item.reason && <small>{item.reason}</small>}</div>)}</div></section>
    <section className="panel usage-detail"><PanelHeader title="Token accounting" subtitle="Only provider-reported counts are shown" /><div className="token-accounting"><div><span>Input tokens</span><strong>{current?.input_tokens ?? investigation?.token_usage.input ?? 'Unavailable'}</strong></div><div><span>Output tokens</span><strong>{current?.output_tokens ?? investigation?.token_usage.output ?? 'Unavailable'}</strong></div><div><span>Runtime mode</span><strong>{runtimeLabel}</strong></div><div><span>Provider status</span><strong>{providerLabel(providerHealth)}</strong></div><div><span>Fallback status</span><strong>{titleCase(current?.fallback_status ?? investigation?.fallback_status ?? 'unavailable')}</strong></div><div><span>Mean latency</span><strong>{current?.mean_latency_seconds == null ? 'Unavailable' : `${current.mean_latency_seconds}s`}</strong></div><div><span>Evidence confidence</span><strong>{investigation?.diagnosis?.confidence == null ? 'Unavailable' : `${Math.round(investigation.diagnosis.confidence * 100)}%`}</strong></div><div><span>Investigation tool calls</span><strong>{investigation?.tool_calls ?? 'Select an investigation'}</strong></div><div><span>Investigation LLM calls</span><strong>{investigation?.llm_calls ?? investigation?.token_usage.requests ?? 'Unavailable'}</strong></div></div></section>
    <div className="usage-note"><CircleHelp size={16} /><span>Local diagnostic mode does not call a language model. Hybrid mode keeps the local evidence assessment and reports Gemini fallback explicitly.</span></div>
  </>;
}

function UsageCard({ label, value, note, icon: Icon }: { label: string; value: string | number; note: string; icon: typeof Activity }) {
  return <div className="panel usage-card"><span className="usage-card-icon"><Icon size={16} /></span><span className="usage-card-label">{label}</span><strong>{value}</strong><small>{note}</small></div>;
}

function SettingsPage({ mode }: { mode: string }) {
  return <>
    <PageHeading eyebrow="CONFIGURATION · SAFETY" title="Settings" description="Runtime configuration currently exposed by this read-only workspace." />
    <section className="panel settings-panel"><PanelHeader title="Runtime profile" subtitle="Values reported by the current session" /><div className="settings-row"><div className="settings-row-icon"><Sparkles size={16} /></div><div><strong>AI provider state</strong><small>Provider configuration is managed in the NEDQ backend environment.</small></div><StatusPill value={mode === 'live_ai' ? 'Live AI' : mode === 'hybrid' ? 'Hybrid evidence engine' : mode === 'local_diagnostic' ? 'Local diagnostic' : 'Provider unavailable'} /></div><div className="settings-row"><div className="settings-row-icon"><ShieldCheck size={16} /></div><div><strong>Source access</strong><small>Investigation connector actions are read-only.</small></div><StatusPill value="Enforced" /></div><div className="settings-row"><div className="settings-row-icon"><Database size={16} /></div><div><strong>Tool registry</strong><small>Only registered investigation tools are available to the runtime.</small></div><StatusPill value="Restricted" /></div></section>
    <div className="security-note"><ShieldCheck size={17} /><div><strong>Configuration changes are managed server-side</strong><span>This workspace does not expose credential values or allow modifications to monitored systems.</span></div></div>
  </>;
}

function ManualSignalModal({ onClose, onSubmit }: { onClose: () => void; onSubmit: (service: string, summary: string) => void }) {
  const [service, setService] = useState('');
  const [summary, setSummary] = useState('');
  const submit = (event: FormEvent) => { event.preventDefault(); if (service.trim() && summary.trim()) onSubmit(service.trim(), summary.trim()); };
  return <div className="modal-scrim" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><form className="signal-modal" onSubmit={submit}><div className="modal-top"><div><span className="eyebrow">NEW INVESTIGATION</span><h2>Submit an abnormal signal</h2></div><button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}><X size={18} /></button></div><p>Enter an observed condition. NEDQ will investigate using configured read-only sources and report any evidence gaps.</p><label>Service name<input autoFocus maxLength={120} value={service} onChange={(event) => setService(event.target.value)} placeholder="e.g. analytics-pipeline" required /></label><label>Observed signal<textarea maxLength={1000} value={summary} onChange={(event) => setSummary(event.target.value)} placeholder="Describe the abnormal behavior that was observed" required rows={4} /></label><div className="modal-safety"><ShieldCheck size={15} />This action starts an investigation. It does not change the monitored system.</div><div className="modal-actions"><button className="secondary-button" type="button" onClick={onClose}>Cancel</button><button className="primary-button" type="submit" disabled={!service.trim() || !summary.trim()}>Start investigation <ArrowRight size={15} /></button></div></form></div>;
}

export default App;
