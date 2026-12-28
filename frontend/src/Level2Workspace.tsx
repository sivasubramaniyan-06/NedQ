import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Activity, AlertCircle, ArrowRight, Boxes, Check, Download, FlaskConical, Network, RefreshCw, ShieldCheck } from 'lucide-react';
import { api, apiUrl, readableError, request } from './api';
import type { Dependencies, Investigation, InvestigationSummary, Page } from './types';
import './level2.css';

type Agent = { role: string; status: string; started_at?: string | null; completed_at?: string | null; duration_ms?: number | null; tools: string[]; evidence_ids: string[]; tool_calls: number; llm_calls: number; retries: number; summary?: string };
type AgentEvent = { role: string; status: string; at: string; summary: string };
type ImpactItem = { description: string; value?: unknown; evidence_ids: string[] };
type Impact = { confirmed: ImpactItem[]; estimated: ImpactItem[]; potential: ImpactItem[]; unknown: ImpactItem[]; affected_services?: string[] };
type Intelligence = { investigation_id: string; status: string; agents: Agent[]; events: AgentEvent[]; impact: Impact };
type Option = { id: string; title: string; rationale: string; evidence_ids: string[]; prerequisites: string[]; risks: string[]; side_effects: string[]; validation: string[]; success_criteria: string[]; rollback_triggers: string[]; rollback_considerations: string[]; simulation_operation?: string | null };
type Decision = { action: string; reviewer: string; comment: string; created_at: string };
type Critic = { status: string; findings: { severity: string; description: string; evidence_ids: string[] }[]; critical_contradictions: string[]; evidence_ids: string[]; mode: string; model?: string | null };
type Package = { id: string; version: number; created_at: string; incident_id: string; investigation_id: string; summary: string; severity: string; failure_domain: string; affected_services: string[]; timeline: Record<string, unknown>[]; root_cause: string; causal_chain: Record<string, unknown>[]; confidence: string; supporting_evidence: Record<string, unknown>[]; contradicting_evidence: Record<string, unknown>[]; missing_information: string[]; hypotheses: Record<string, unknown>[]; options: Option[]; recommended_option_id?: string | null; recommendation_justification: string; business_impact: Record<string, unknown>; simulations: (SimulationResult & { option_id?: string })[]; critic: Critic; usage: Record<string, unknown>; status: string; blockers: string[]; decisions: Decision[]; revision_feedback?: string | null };
type WorkspacePage = 'Agent Control Room' | 'Simulation Lab' | 'Impact Intelligence' | 'Approval Center';
type SimulationOperation = 'transformation_filter_correction' | 'schema_mapping_compatibility' | 'duplicate_record_handling' | 'missing_record_reconciliation' | 'idempotent_replay' | 'freshness_replay' | 'type_conversion_validation' | 'null_handling';
type Measurements = { expected_records: number; output_records: number; recovered_records: number; remaining_missing: number; duplicate_records: number; unexpected_records: number; invalid_records: number; contract_violations: number; correctness_ratio: number | null };
type SimulationResult = { status: string; operation: SimulationOperation; baseline: Measurements | null; simulated: Measurements | null; validation_passed: boolean; duration_ms: number; evidence_ids: string[]; assumptions: string[]; limitations: string[]; message: string; provenance: string; coverage: string };
type WorkspaceInvestigation = Investigation & { intelligence?: { manual_simulations?: SimulationResult[] } };
type SnapshotRecord = { shipment_id?: string | null; region?: string | null; status?: string | null; updated_at?: string | null };
type SnapshotData = { window_start?: string; window_end?: string; eligibility?: string; source_total?: number; processed_total?: number; complete?: boolean; source_records?: SnapshotRecord[]; processed_records?: SnapshotRecord[] };
function snapshotOf(investigation: WorkspaceInvestigation | null): { data: SnapshotData; evidenceId: string } | null {
  const evidence = investigation?.evidence?.find((row) => row.tool === 'get_record_snapshot');
  return evidence?.raw && typeof evidence.raw === 'object' ? { data: evidence.raw as SnapshotData, evidenceId: evidence.id } : null;
}
const operations: SimulationOperation[] = ['transformation_filter_correction', 'schema_mapping_compatibility', 'duplicate_record_handling', 'missing_record_reconciliation', 'idempotent_replay', 'freshness_replay', 'type_conversion_validation', 'null_handling'];

function label(value: string): string {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}
function formatDate(value?: string | null): string {
  if (!value) return 'Unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}
function display(value: unknown): string {
  if (value == null) return 'Unknown';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}
function Status({ value }: { value: string }) {
  const tone = ['completed', 'approved', 'accepted', 'verified', 'passed', 'supported'].includes(value.toLowerCase()) ? 'good' : ['failed', 'blocked', 'rejected', 'error'].includes(value.toLowerCase()) ? 'bad' : ['running', 'collecting_evidence', 'pending', 'investigating'].includes(value.toLowerCase()) ? 'active' : 'neutral';
  return <span className={`l2-status l2-${tone}`}><i />{label(value)}</span>;
}
function Panel({ title, subtitle, children, action }: { title: string; subtitle?: string; children: ReactNode; action?: ReactNode }) {
  return <section className="panel l2-panel"><header className="l2-panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>{children}</section>;
}
function Empty({ children }: { children: ReactNode }) { return <div className="l2-empty"><Activity size={19} /><span>{children}</span></div>; }
function List({ items, empty = 'No information recorded.' }: { items?: string[]; empty?: string }) {
  return items?.length ? <ul className="l2-list">{items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul> : <p className="l2-muted">{empty}</p>;
}
function JsonDetails({ value, title = 'Inspect recorded data' }: { value: unknown; title?: string }) {
  return <details className="l2-details"><summary>{title}</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>;
}
function AdvisoryNotice() {
  return <div className="l2-notice"><ShieldCheck size={19} /><span>NEDQ is advisory only. Approval does not execute changes.</span></div>;
}

export function Level2Workspace({ page, investigations, dependencies, selectedId, onSelect, onNavigate }: { page: WorkspacePage; investigations: InvestigationSummary[]; dependencies: Dependencies; selectedId: string | null; onSelect: (id: string) => void; onNavigate: (page: Page) => void }) {
  const [intelligence, setIntelligence] = useState<Intelligence | null>(null);
  const [investigation, setInvestigation] = useState<WorkspaceInvestigation | null>(null);
  const [packages, setPackages] = useState<Package[]>([]);
  const [packageId, setPackageId] = useState<string | null>(null);
  const [packageFilter, setPackageFilter] = useState('all');
  const [versions, setVersions] = useState<Package[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reviewer, setReviewer] = useState('');
  const [comment, setComment] = useState('');
  const [simulation, setSimulation] = useState<{ investigationId: string; result: SimulationResult } | null>(null);
  const loadSequence = useRef(0);
  const id = selectedId ?? investigations[0]?.id ?? null;
  const selectedPackage = packages.find((item) => item.id === packageId) ?? packages.find((item) => item.investigation_id === id) ?? null;
  const load = useCallback(async () => {
    const sequence = ++loadSequence.current;
    setLoading(true);
    const needsIntelligence = page === 'Agent Control Room' || page === 'Impact Intelligence';
    const [intel, list, run] = await Promise.allSettled([
      needsIntelligence && id ? request<Intelligence>(`/intelligence/${encodeURIComponent(id)}`) : Promise.resolve(null),
      needsIntelligence ? Promise.resolve(null) : request<Package[]>('/approval-packages'),
      id && (page === 'Agent Control Room' || page === 'Simulation Lab' || page === 'Impact Intelligence') ? api.investigation(id) as Promise<WorkspaceInvestigation> : Promise.resolve(null),
    ]);
    if (sequence !== loadSequence.current) return;
    if (intel.status === 'fulfilled') setIntelligence(intel.value);
    else setIntelligence(null);
    if (list.status === 'fulfilled' && list.value) setPackages(list.value);
    else if (list.status === 'rejected') setPackages([]);
    setInvestigation(run.status === 'fulfilled' ? run.value : null);
    const failure = intel.status === 'rejected' ? intel : list.status === 'rejected' ? list : run.status === 'rejected' ? run : null;
    setError(failure ? readableError(failure.reason) : null);
    setLoading(false);
  }, [id, page]);
  useEffect(() => {
    const sequence = loadSequence;
    void load();
    if (!id) return () => { ++sequence.current; };
    const stream = page === 'Agent Control Room' ? new EventSource(apiUrl(`/intelligence/${encodeURIComponent(id)}/stream`)) : api.investigationStream(id);
    let timer: number | undefined;
    const refresh = () => { if (timer) window.clearTimeout(timer); timer = window.setTimeout(() => void load(), 300); };
    stream.onmessage = refresh;
    stream.addEventListener('done', () => { stream.close(); refresh(); });
    stream.onerror = () => { stream.close(); };
    return () => { ++sequence.current; stream.close(); if (timer) window.clearTimeout(timer); };
  }, [id, load, page]);
  useEffect(() => {
    if (!selectedPackage) { setVersions([]); return; }
    let alive = true;
    request<Package[]>(`/approval-packages/${encodeURIComponent(selectedPackage.id)}/versions`).then((rows) => { if (alive) setVersions(rows); }).catch(() => { if (alive) setVersions([]); });
    return () => { alive = false; };
  }, [selectedPackage]);
  async function createPackage() {
    if (!id) return;
    setBusy(true); setError(null);
    try {
      const item = await request<Package>('/approval-packages', { method: 'POST', body: JSON.stringify({ investigation_id: id }) });
      setPackageId(item.id); await load();
    } catch (err) { setError(readableError(err)); }
    finally { setBusy(false); }
  }
  async function decide(action: Decision['action']) {
    if (!selectedPackage || !reviewer.trim()) return;
    setBusy(true); setError(null);
    try {
      await request<Package>(`/approval-packages/${encodeURIComponent(selectedPackage.id)}/decisions`, { method: 'POST', body: JSON.stringify({ action, version: selectedPackage.version, reviewer: reviewer.trim(), comment: comment.trim() }) });
      setComment(''); await load();
    } catch (err) { setError(readableError(err)); }
    finally { setBusy(false); }
  }
  async function revise() {
    if (!selectedPackage || !reviewer.trim() || !comment.trim()) return;
    setBusy(true); setError(null);
    try {
      const item = await request<Package>(`/approval-packages/${encodeURIComponent(selectedPackage.id)}/revision`, { method: 'POST', body: JSON.stringify({ version: selectedPackage.version, reviewer: reviewer.trim(), comment: comment.trim() }) });
      setPackageId(item.id); setComment(''); await load();
    } catch (err) { setError(readableError(err)); }
    finally { setBusy(false); }
  }
  async function download(format: 'json' | 'html') {
    if (!selectedPackage) return;
    setError(null);
    try {
      const response = await fetch(apiUrl(`/approval-packages/${encodeURIComponent(selectedPackage.id)}/export?format=${format}`));
      if (!response.ok) throw new Error(`Export failed (${response.status})`);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a'); link.href = url; link.download = `nedq-advisory-${selectedPackage.id}-v${selectedPackage.version}.${format}`; link.click(); URL.revokeObjectURL(url);
    } catch (err) { setError(readableError(err)); }
  }
  async function simulate(input: Record<string, unknown>) {
    if (!id) return;
    setBusy(true); setError(null);
    try {
      const result = await request<SimulationResult>(`/investigations/${encodeURIComponent(id)}/simulate`, { method: 'POST', body: JSON.stringify(input) });
      setSimulation({ investigationId: id, result });
      await load();
    } catch (err) { setError(readableError(err)); }
    finally { setBusy(false); }
  }
  const descriptions: Record<WorkspacePage, string> = {
    'Agent Control Room': 'Follow specialist execution, evidence sharing, and the investigation timeline.',
    'Simulation Lab': 'Compare isolated simulation outcomes for proposed advisory options.',
    'Impact Intelligence': 'Review confirmed, estimated, potential, and unknown business impact.',
    'Approval Center': 'Review evidence and record a human decision on a versioned advisory.',
  };
  return <>
    <div className="page-heading"><div><div className="eyebrow">LEVEL 2 WORKSPACE</div><h1>{page}</h1><p>{descriptions[page]}</p></div><button className="secondary-button" onClick={() => void load()} disabled={loading}><RefreshCw size={15} />Refresh</button></div>
    <AdvisoryNotice />
    <div className="l2-toolbar"><label>Investigation <select aria-label="Investigation" value={id ?? ''} onChange={(event) => { setPackageId(null); onSelect(event.target.value); }}><option value="" disabled>Select an investigation</option>{id && !investigations.some((item) => item.id === id) && <option value={id}>{id}</option>}{investigations.map((item) => <option key={item.id} value={item.id}>{item.service ?? item.signal?.service ?? item.id} · {item.id} · {label(item.status)}</option>)}</select></label>{!investigations.length && <button className="secondary-button" onClick={() => onNavigate('Investigations')}>Open investigations <ArrowRight size={15} /></button>}</div>
    {error && <div role="alert" className="l2-error"><AlertCircle size={17} />{error}</div>}
    {loading && !intelligence && !packages.length && <Empty>Loading workspace data…</Empty>}
    {!loading && !id && page !== 'Approval Center' && <Empty>Select or start an investigation to view recorded results.</Empty>}
    {page === 'Agent Control Room' && intelligence?.investigation_id === id && <ControlRoom data={intelligence} investigation={investigation?.id === id ? investigation : null} />}
    {page === 'Impact Intelligence' && intelligence?.investigation_id === id && <ImpactView data={intelligence} dependencies={dependencies} investigation={investigation?.id === id ? investigation : null} />}
    {page === 'Simulation Lab' && <SimulationView item={selectedPackage} investigation={investigation?.id === id ? investigation : null} result={simulation?.investigationId === id ? simulation.result : null} onSimulate={simulate} onPrepare={() => onNavigate('Approval Center')} canSimulate={!!id && !!investigations.find((item) => item.id === id && ['completed', 'insufficient_evidence'].includes(item.status))} busy={busy} />}
    {page === 'Approval Center' && <>
      <Panel title="Advisory packages" subtitle="Select a package or prepare one from an investigation." action={<button className="primary-button" onClick={() => void createPackage()} disabled={!id || busy || !!selectedPackage}>{busy ? 'Preparing…' : 'Prepare advisory'}<ArrowRight size={15} /></button>}>
        {packages.length > 0 && <div className="l2-filter"><label>Review status <select value={packageFilter} onChange={(event) => setPackageFilter(event.target.value)}>{['all', 'pending', 'blocked', 'approved', 'rejected', 'revision_requested'].map((status) => <option value={status} key={status}>{label(status)} ({status === 'all' ? packages.length : packages.filter((item) => item.status === status).length})</option>)}</select></label></div>}
        {packages.some((item) => packageFilter === 'all' || item.status === packageFilter) ? <div className="l2-package-list">{packages.filter((item) => packageFilter === 'all' || item.status === packageFilter).map((item) => <button key={item.id} className={selectedPackage?.id === item.id ? 'selected' : ''} onClick={() => { setPackageId(item.id); onSelect(item.investigation_id); }}><span><strong>{item.summary}</strong><small>{item.id} · Version {item.version}</small></span><Status value={item.status} /></button>)}</div> : <Empty>{packages.length ? 'No advisories match this review status.' : 'No advisory packages have been created.'}</Empty>}
      </Panel>
      {selectedPackage && (packageFilter === 'all' || selectedPackage.status === packageFilter) && <>
        <PackageReview item={selectedPackage} />
        <Panel title="Human review" subtitle="Decisions are recorded for this package version.">
          <form className="l2-review-form" onSubmit={(event: FormEvent) => { event.preventDefault(); }}>
            <label>Reviewer<input value={reviewer} maxLength={120} onChange={(event) => setReviewer(event.target.value)} placeholder="Reviewer name" required /></label>
            <label>Comment<textarea value={comment} maxLength={2000} onChange={(event) => setComment(event.target.value)} placeholder="Review notes or requested changes" /></label>
            <div className="l2-actions">
              <button type="button" className="primary-button" disabled={busy || !reviewer.trim() || selectedPackage.status !== 'pending'} onClick={() => void decide('approve')}><Check size={15} />Approve advisory</button>
              <button type="button" className="secondary-button" disabled={busy || !reviewer.trim() || !['pending', 'blocked'].includes(selectedPackage.status)} onClick={() => void decide('reject')}>Reject</button>
              <button type="button" className="secondary-button" disabled={busy || !reviewer.trim() || !comment.trim() || !['pending', 'blocked'].includes(selectedPackage.status)} onClick={() => void decide('request_revision')}>Request revision</button>
              {selectedPackage.status === 'revision_requested' && <button type="button" className="secondary-button" disabled={busy || !reviewer.trim() || !comment.trim()} onClick={() => void revise()}>Create revised version</button>}
            </div>
          </form>
        </Panel>
        <Panel title="Version history and decisions" subtitle="Recorded review history for this advisory.">
          <List items={versions.map((version) => `Version ${version.version} · ${label(version.status)} · ${formatDate(version.created_at)}`)} />
          <List items={selectedPackage.decisions.map((decision) => `${label(decision.action)} by ${decision.reviewer} · ${formatDate(decision.created_at)}${decision.comment ? ` · ${decision.comment}` : ''}`)} empty="No decisions recorded for this version." />
        </Panel>
        <div className="l2-actions"><button className="secondary-button" onClick={() => void download('json')}><Download size={15} />Export JSON</button><button className="secondary-button" onClick={() => void download('html')}><Download size={15} />Export HTML</button></div>
      </>}
    </>}
    {!loading && !error && id && !intelligence && (page === 'Agent Control Room' || page === 'Impact Intelligence') && <Empty>No intelligence record is available for this investigation.</Empty>}
  </>;
}

function ControlRoom({ data, investigation }: { data: Intelligence; investigation: WorkspaceInvestigation | null }) {
  const resolved = data.agents.filter((agent) => ['completed', 'blocked', 'failed', 'skipped', 'cancelled'].includes(agent.status)).length;
  const active = data.agents.filter((agent) => ['running', 'collecting_evidence'].includes(agent.status)).length;
  return <>
    <Panel title="Master orchestrator" subtitle={`Investigation ${data.investigation_id}`} action={<Status value={data.status} />}>
      <div className="l2-run-summary">
        <div><strong>{resolved} / {data.agents.length}</strong><small>Specialists resolved</small></div>
        <div><strong>{active}</strong><small>Active specialists</small></div>
        <div><strong>{investigation?.token_usage?.input == null ? 'Unavailable' : investigation.token_usage.input.toLocaleString()}</strong><small>Input tokens</small></div>
        <div><strong>{investigation?.token_usage?.output == null ? 'Unavailable' : investigation.token_usage.output.toLocaleString()}</strong><small>Output tokens</small></div>
      </div>
      <div className="l2-progress" role="progressbar" aria-label="Specialists resolved" aria-valuemin={0} aria-valuemax={data.agents.length} aria-valuenow={resolved}><span style={{ width: `${data.agents.length ? resolved / data.agents.length * 100 : 0}%` }} /></div>
      <div className="l2-agent-grid">{data.agents.map((agent) => <article className="l2-agent" key={agent.role}>
        <div className="l2-agent-top"><span className="l2-agent-icon"><Boxes size={17} /></span><Status value={agent.status} /></div>
        <h3>{label(agent.role)}</h3><p>{agent.summary || 'No decision recorded yet.'}</p>
        <div className="l2-metrics"><span>{agent.duration_ms == null ? 'Duration unavailable' : `${(agent.duration_ms / 1000).toFixed(2)} s`}</span><span>{agent.tool_calls} tools</span><span>{agent.llm_calls} model calls</span><span>{agent.retries} retries</span></div>
        <div className="l2-agent-tools"><strong>Tools</strong><List items={agent.tools} empty="No tools recorded." /><strong>Evidence</strong><List items={agent.evidence_ids} empty="No evidence exchanged." /></div>
      </article>)}</div>
    </Panel>
    <Panel title="Decision timeline" subtitle="Recorded specialist progress and decisions.">
      {data.events.length ? <ol className="l2-timeline">{data.events.map((event, index) => <li key={`${event.at}-${index}`}><span className="l2-timeline-dot" /><div><strong>{label(event.role)}</strong> <Status value={event.status} /><p>{event.summary}</p><small>{formatDate(event.at)}</small></div></li>)}</ol> : <Empty>No specialist events have been recorded.</Empty>}
    </Panel>
  </>;
}
function ImpactView({ data, dependencies, investigation }: { data: Intelligence; dependencies: Dependencies; investigation: WorkspaceInvestigation | null }) {
  const groups: ('confirmed' | 'estimated' | 'potential' | 'unknown')[] = ['confirmed', 'estimated', 'potential', 'unknown'];
  const snapshot = snapshotOf(investigation);
  const regions = new Map<string, number>();
  for (const record of snapshot?.data.source_records ?? []) {
    if (record.region) regions.set(record.region, (regions.get(record.region) ?? 0) + 1);
  }
  const processedIds = new Set((snapshot?.data.processed_records ?? []).map((record) => record.shipment_id).filter(Boolean));
  const missing = (snapshot?.data.source_records ?? []).filter((record) => record.shipment_id && !processedIds.has(record.shipment_id)).length;
  return <><Panel title="Business impact" subtitle={`Evidence from ${data.investigation_id}`} action={<Network size={18} />}>
    {data.impact?.affected_services?.length ? <div className="l2-recommended"><strong>Confirmed affected services</strong><List items={data.impact.affected_services} /></div> : null}
    <div className="l2-impact-grid">{groups.map((group) => <article className="l2-impact" key={group}><h3>{label(group)} impact</h3>
      {data.impact?.[group]?.length ? data.impact[group].map((item, index) => <div className="l2-impact-item" key={index}><strong>{item.description}</strong>{item.value && typeof item.value === 'object' ? <dl className="l2-impact-values">{Object.entries(item.value).map(([key, value]) => <div key={key}><dt>{label(key)}</dt><dd>{display(value)}</dd></div>)}</dl> : <p>{display(item.value)}</p>}<small>{item.evidence_ids?.join(', ') || 'No evidence references'}</small></div>) : <p className="l2-muted">No {group} impact recorded.</p>}
    </article>)}</div>
  </Panel>
  <Panel title="Shipment distribution" subtitle="Counts from the retrieved snapshot, within its observed window.">
    {snapshot ? <>
      <div className="l2-run-summary"><div><strong>{missing}</strong><small>Source IDs absent from retrieved output</small></div><div><strong>{snapshot.data.complete ? 'Complete' : 'Partial'}</strong><small>Snapshot coverage</small></div></div>
      {regions.size ? <div className="l2-impact-grid">{Array.from(regions.entries()).map(([region, count]) => <article className="l2-impact" key={region}><h3>{region}</h3><strong>{count} source records</strong></article>)}</div> : <Empty>No regional values were returned.</Empty>}
      <p className="l2-muted">Observation window {formatDate(snapshot.data.window_start)} to {formatDate(snapshot.data.window_end)} · Evidence {snapshot.evidenceId}</p>
      <p className="l2-muted">Incident duration and financial impact require separate evidence.</p>
    </> : <Empty>No record snapshot has been retrieved for this investigation.</Empty>}
  </Panel>
  <ImpactGraph dependencies={dependencies} affected={data.impact?.affected_services ?? []} />
  </>;
}
function ImpactGraph({ dependencies, affected }: { dependencies: Dependencies; affected: string[] }) {
  const [selected, setSelected] = useState<string | null>(null);
  const nodes = dependencies.nodes;
  const positions = new Map(nodes.map((node, index) => {
    const angle = (2 * Math.PI * index / Math.max(1, nodes.length)) - Math.PI / 2;
    return [node.id, { x: 360 + 210 * Math.cos(angle), y: 185 + 125 * Math.sin(angle) }];
  }));
  const related = dependencies.edges.filter((edge) => edge.source === selected || edge.target === selected);
  return <Panel title="Service dependencies" subtitle="Select a service to inspect its recorded relationships. Arrows point to dependencies.">
    {nodes.length ? <><svg className="l2-graph" viewBox="0 0 720 370" role="img" aria-label="Directed service dependency graph">
      <defs><marker id="l2-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#738bae" /></marker></defs>
      {dependencies.edges.map((edge, index) => {
        const a = positions.get(edge.source), b = positions.get(edge.target);
        if (!a || !b) return null;
        const dx = b.x - a.x, dy = b.y - a.y, distance = Math.hypot(dx, dy) || 1;
        return <line key={index} x1={a.x + dx / distance * 38} y1={a.y + dy / distance * 38} x2={b.x - dx / distance * 42} y2={b.y - dy / distance * 42} stroke="#8399b6" strokeWidth="1.8" markerEnd="url(#l2-arrow)" />;
      })}
      {nodes.map((node) => { const pos = positions.get(node.id)!; return <g key={node.id} tabIndex={0} role="button" aria-label={`Inspect ${node.label}`} onClick={() => setSelected(node.id)} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); setSelected(node.id); } }}>
        <circle cx={pos.x} cy={pos.y} r="35" className={selected === node.id ? 'selected' : affected.includes(node.id) ? 'affected' : ''} />
        <text x={pos.x} y={pos.y + 4} textAnchor="middle">{node.label.length > 14 ? `${node.label.slice(0, 13)}…` : node.label}</text>
      </g>; })}
    </svg>
    {selected && <div className="l2-recommended"><strong>{selected}</strong><List items={related.map((edge) => `${edge.source} → ${edge.target}`)} empty="No recorded relationships for this service." /></div>}</> : <Empty>No dependency telemetry is available.</Empty>}
  </Panel>;
}
function SimulationView({ item, investigation, result, onSimulate, onPrepare, canSimulate, busy }: { item: Package | null; investigation: WorkspaceInvestigation | null; result: SimulationResult | null; onSimulate: (input: Record<string, unknown>) => Promise<void>; onPrepare: () => void; canSimulate: boolean; busy: boolean }) {
  const [operation, setOperation] = useState<SimulationOperation>('missing_record_reconciliation');
  const [field, setField] = useState('');
  const [values, setValues] = useState('');
  const [source, setSource] = useState('');
  const [target, setTarget] = useState('');
  const [targetType, setTargetType] = useState('string');
  const [strategy, setStrategy] = useState<'drop' | 'fill'>('drop');
  const [fill, setFill] = useState('');
  const [inputError, setInputError] = useState<string | null>(null);
  const snapshot = snapshotOf(investigation);
  const history = investigation?.intelligence?.manual_simulations ?? [];
  function submit(event: FormEvent) {
    event.preventDefault();
    setInputError(null);
    const input: Record<string, unknown> = { operation };
    if (['transformation_filter_correction', 'type_conversion_validation', 'null_handling'].includes(operation)) input.field = field.trim();
    if (operation === 'transformation_filter_correction') {
      try {
        const parsed: unknown = JSON.parse(values);
        if (!Array.isArray(parsed) || !parsed.length || parsed.some((v) => v !== null && !['string', 'number', 'boolean'].includes(typeof v))) throw new Error('Enter a JSON array of scalar values.');
        input.allowed_values = parsed;
      } catch { setInputError('Enter eligible values as a JSON array, for example ["north","south"].'); return; }
    }
    if (operation === 'schema_mapping_compatibility') { input.source_field = source.trim(); input.target_field = target.trim(); }
    if (operation === 'type_conversion_validation') input.target_type = targetType;
    if (operation === 'null_handling') { input.null_strategy = strategy; if (strategy === 'fill') input.fill_value = fill; }
    void onSimulate(input);
  }
  return <>
    <Panel title="Original data snapshot" subtitle="Bounded records retrieved through the read-only connector.">
      {snapshot ? <>
        <div className="l2-run-summary"><div><strong>{display(snapshot.data.source_total)}</strong><small>Source records</small></div><div><strong>{display(snapshot.data.processed_total)}</strong><small>Processed records</small></div><div><strong>{snapshot.data.complete ? 'Complete' : 'Partial'}</strong><small>Snapshot coverage</small></div></div>
        <p className="l2-muted">{formatDate(snapshot.data.window_start)} to {formatDate(snapshot.data.window_end)} · {snapshot.evidenceId}</p>
        <p className="l2-muted">{snapshot.data.eligibility}</p>
        <JsonDetails title="Inspect first five source records" value={(snapshot.data.source_records ?? []).slice(0, 5).map(({ shipment_id, region, status, updated_at }) => ({ shipment_id, region, status, updated_at }))} />
      </> : <Empty>A bounded snapshot is retrieved when a simulation runs or an advisory is prepared.</Empty>}
    </Panel>
    <Panel title="Candidate remedies" subtitle="Evidence-supported options from the advisory package." action={!item ? <button className="secondary-button" onClick={onPrepare}>Open Approval Center <ArrowRight size={15} /></button> : undefined}>
      {item?.options.length ? <div className="l2-simulation-list">{item.options.map((option) => <article className="l2-option" key={option.id}><strong>{option.title}{item.recommended_option_id === option.id ? ' · Recommended' : ''}</strong><p>{option.rationale}</p></article>)}</div> : <Empty>No supported candidate remedies have been prepared.</Empty>}
    </Panel>
    <Panel title="Isolated simulation" subtitle="Run a registered operation against evidence from this investigation. Results describe a simulation only.">
      <form className="l2-sim-form" onSubmit={submit}>
        <label>Operation<select value={operation} onChange={(event) => { setOperation(event.target.value as SimulationOperation); setInputError(null); }}>{operations.map((op) => <option key={op} value={op}>{label(op)}</option>)}</select></label>
        {['transformation_filter_correction', 'type_conversion_validation', 'null_handling'].includes(operation) && <label>Observed field<input required pattern="[A-Za-z_][A-Za-z0-9_]{0,63}" value={field} onChange={(event) => setField(event.target.value)} placeholder="Field name" /></label>}
        {operation === 'transformation_filter_correction' && <label>Eligible values (JSON)<input required value={values} onChange={(event) => setValues(event.target.value)} placeholder='["north","south"]' /></label>}
        {operation === 'schema_mapping_compatibility' && <><label>Source field<input required pattern="[A-Za-z_][A-Za-z0-9_]{0,63}" value={source} onChange={(event) => setSource(event.target.value)} /></label><label>Target field<input required pattern="[A-Za-z_][A-Za-z0-9_]{0,63}" value={target} onChange={(event) => setTarget(event.target.value)} /></label></>}
        {operation === 'type_conversion_validation' && <label>Target type<select value={targetType} onChange={(event) => setTargetType(event.target.value)}>{['string', 'integer', 'number', 'boolean'].map((type) => <option key={type}>{type}</option>)}</select></label>}
        {operation === 'null_handling' && <><label>Null strategy<select value={strategy} onChange={(event) => setStrategy(event.target.value as 'drop' | 'fill')}><option value="drop">Drop</option><option value="fill">Fill</option></select></label>{strategy === 'fill' && <label>Fill value<input required value={fill} onChange={(event) => setFill(event.target.value)} /></label>}</>}
        <button className="primary-button" type="submit" disabled={busy || !canSimulate}><FlaskConical size={15} />{busy ? 'Running…' : 'Run simulation'}</button>
      </form>
      {inputError && <div className="l2-error" role="alert">{inputError}</div>}
      {!canSimulate && <p className="l2-muted">Select an investigation with representative record evidence to run a simulation.</p>}
    </Panel>
    <Panel title="Simulation results" subtitle="Measured baseline and simulated outcomes">
      {result ? <SimulationResultView result={result} /> : <Empty>No simulation has been run in this view.</Empty>}
      {history.length ? <><h3 className="l2-subhead">Recorded manual simulations</h3>{history.map((row, index) => <details className="l2-details" key={index}><summary>{label(row.operation)} · {label(row.status)}</summary><SimulationResultView result={row} /></details>)}</> : null}
      {item?.simulations?.length ? <><h3 className="l2-subhead">Advisory simulation history</h3>{item.simulations.map((row, index) => <JsonDetails key={index} value={row} title={`Recorded simulation ${index + 1}`} />)}</> : null}
    </Panel>
  </>;
}
function SimulationResultView({ result }: { result: SimulationResult }) {
  const measures: [keyof Measurements, string][] = [['expected_records', 'Expected records'], ['output_records', 'Output records'], ['recovered_records', 'Recovered records'], ['remaining_missing', 'Remaining missing'], ['duplicate_records', 'Duplicates'], ['unexpected_records', 'Unexpected records'], ['invalid_records', 'Invalid records'], ['contract_violations', 'Contract violations'], ['correctness_ratio', 'Correctness ratio']];
  return <div className="l2-simulation-list">
    <div className="l2-agent-top"><strong>{label(result.operation)}</strong><Status value={result.status} /></div>
    <p className="l2-muted">Isolated simulation · Coverage {result.coverage} · {result.duration_ms.toFixed(1)} ms</p>
    <p>{result.message}</p>
    {result.baseline && result.simulated && <div className="l2-comparison"><div className="l2-comparison-head"><span>Measurement</span><span>Baseline</span><span>Simulated</span></div>{measures.map(([key, name]) => <div key={key}><span>{name}</span><span>{display(result.baseline?.[key])}</span><span>{display(result.simulated?.[key])}</span></div>)}</div>}
    {result.simulated && result.simulated.expected_records > 0 && <div className="l2-bars"><span>Correctness ratio</span>{(['baseline', 'simulated'] as const).map((key) => <div key={key}><small>{label(key)}</small><div><i style={{ width: `${Math.max(0, Math.min(100, (result[key]?.correctness_ratio ?? 0) * 100))}%` }} /></div><strong>{result[key]?.correctness_ratio == null ? 'Unknown' : `${((result[key]?.correctness_ratio ?? 0) * 100).toFixed(1)}%`}</strong></div>)}</div>}
    {result.status === 'completed' ? <Status value={result.validation_passed ? 'passed' : 'failed'} /> : <Status value={result.status} />}
    <h3 className="l2-subhead">Assumptions</h3><List items={result.assumptions} />
    <h3 className="l2-subhead">Limitations</h3><List items={result.limitations} />
    <h3 className="l2-subhead">Snapshot evidence</h3><List items={result.evidence_ids} />
  </div>;
}
function PackageReview({ item }: { item: Package }) {
  const recommended = item.options.find((option) => option.id === item.recommended_option_id);
  return <>
    <Panel title="Advisory assessment" subtitle={`${item.id} · Version ${item.version} · ${formatDate(item.created_at)}`} action={<Status value={item.status} />}>
      <div className="l2-assessment"><div><small>Incident</small><strong>{item.summary}</strong></div><div><small>Root cause</small><strong>{item.root_cause}</strong></div><div><small>Confidence</small><strong>{label(item.confidence)}</strong></div><div><small>Services</small><strong>{item.affected_services.join(', ') || 'Not established'}</strong></div><div><small>Severity</small><strong>{label(item.severity)}</strong></div><div><small>Failure domain</small><strong>{label(item.failure_domain)}</strong></div></div>
      {item.blockers.length > 0 && <div className="l2-error"><AlertCircle size={16} /><div><strong>Approval blocked</strong><List items={item.blockers} /></div></div>}
      <h3 className="l2-subhead">Supporting evidence</h3><JsonDetails value={item.supporting_evidence} title={`${item.supporting_evidence.length} evidence records`} />
      <h3 className="l2-subhead">Contradicting evidence</h3><JsonDetails value={item.contradicting_evidence} title={`${item.contradicting_evidence.length} evidence records`} />
      <h3 className="l2-subhead">Missing information</h3><List items={item.missing_information} />
    </Panel>
    <Panel title="Remediation options" subtitle="Recommendations are advisory and require operational review.">
      {recommended && <div className="l2-recommended"><strong>Recommended · {recommended.title}</strong><p>{item.recommendation_justification}</p></div>}
      {item.options.length ? item.options.map((option) => <article className="l2-option" key={option.id}><h3>{option.title}</h3><p>{option.rationale}</p><div className="l2-option-grid">{([['Prerequisites', option.prerequisites], ['Risks', option.risks], ['Side effects', option.side_effects], ['Validation', option.validation], ['Success criteria', option.success_criteria], ['Rollback triggers', option.rollback_triggers], ['Rollback considerations', option.rollback_considerations], ['Evidence', option.evidence_ids]] as [string, string[]][]).map(([title, items]) => <div key={title}><strong>{title}</strong><List items={items} /></div>)}</div></article>) : <Empty>No supported remediation options are available.</Empty>}
    </Panel>
    <Panel title="Candidate simulations" subtitle="Measured outcomes from isolated simulations.">
      {item.simulations.length ? item.simulations.map((result, index) => <details className="l2-details" key={index}><summary>{item.options.find((option) => option.id === result.option_id)?.title ?? label(result.operation)} · {label(result.status)}</summary><SimulationResultView result={result} /></details>) : <Empty>No candidate simulations were recorded.</Empty>}
    </Panel>
    <Panel title="Independent review" subtitle={`Review mode ${label(item.critic.mode)}`} action={<Status value={item.critic.status} />}>
      <List items={item.critic.findings.map((finding) => `${label(finding.severity)} · ${finding.description}${finding.evidence_ids.length ? ` · ${finding.evidence_ids.join(', ')}` : ''}`)} />
      <List items={item.critic.critical_contradictions} empty="No critical contradictions recorded." />
      <JsonDetails value={{ impact: item.business_impact, timeline: item.timeline, hypotheses: item.hypotheses, causal_chain: item.causal_chain, usage: item.usage }} title="Inspect supporting package data" />
    </Panel>
  </>;
}
