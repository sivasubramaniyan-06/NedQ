import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import {
  Activity, AlertCircle, Check, ChevronDown, CircleHelp, Clock3, Database,
  KeyRound, Layers3, LockKeyhole, RefreshCw, RotateCcw, ShieldCheck,
  Sparkles, Zap,
} from 'lucide-react';
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { readableError, request } from './api';
import type { Investigation, ProviderHealth, ProviderInventoryItem } from './types';

type Tab = 'Providers' | 'Model Routing' | 'Usage Analytics' | 'Connection Tests' | 'Policies & Budgets';

interface ProviderCard {
  id: string;
  label: string;
  type: string;
  provider: string;
  model?: string | null;
  configured: boolean;
  reachable?: boolean | null;
  active: boolean;
  configuration_source: string;
  verification_status: string;
  last_verified_at?: string | null;
  last_inference_at?: string | null;
  last_latency_ms?: number | null;
  last_error?: string | null;
  requests?: number | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
  reason?: string | null;
}

interface UsageRow {
  id: string;
  created_at?: string;
  status?: string;
  mode?: string;
  provider?: string;
  model?: string;
  input_tokens?: number | null;
  output_tokens?: number | null;
  successful_requests?: number | null;
  failed_requests?: number | null;
  provider_requests?: number | null;
  internal_llm_calls?: number | null;
  tool_calls?: number | null;
  mean_latency_ms?: number | null;
  fallback_status?: string;
}

interface Analytics {
  filters: { time_range: string; investigation_id?: string | null; provider?: string | null; model?: string | null };
  totals: Record<string, number | string | null>;
  investigations: UsageRow[];
  charts: {
    tokens_over_time: { date: string; input_tokens: number; output_tokens: number }[];
    provider_distribution: { provider: string; investigations: number; requests: number }[];
    latency: { investigation_id: string; model?: string; latency_ms: number }[];
    tool_usage: { tool: string; calls: number }[];
    request_outcomes: { outcome: string; requests: number | null }[];
  };
}

interface AdminStatus {
  enabled: boolean;
  session_seconds: number;
  credential_storage: string;
  browser_storage: string;
}

interface Policies {
  max_llm_calls: number;
  max_provider_requests: number;
  max_model_tokens: number;
  max_model_input_tokens: number;
  max_model_output_tokens: number;
  max_tool_calls: number;
  max_investigation_seconds: number;
  provider_retry_count: number;
  provider_timeout_seconds: number;
  cloud_inference_enabled: boolean;
  preferred_provider: string;
  fallback_provider?: string | null;
  routing: string;
  persistence: string;
}

const tabs: Tab[] = ['Providers', 'Model Routing', 'Usage Analytics', 'Connection Tests', 'Policies & Budgets'];

const setupVariables: Record<string, string> = {
  gemini: 'NEDQ_GEMINI_API_KEY and NEDQ_GEMINI_MODEL',
  openai: 'NEDQ_OPENAI_API_KEY and NEDQ_OPENAI_MODEL',
  ollama: 'NEDQ_OLLAMA_URL and NEDQ_OLLAMA_MODEL',
  hybrid: 'NEDQ_GEMINI_API_KEY and NEDQ_GEMINI_MODEL',
};

function show(value: unknown): string {
  if (value === null || value === undefined || value === '') return 'Unavailable';
  return String(value);
}

function time(value?: string | null): string {
  if (!value) return 'Not verified';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function statusLabel(value: string) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function UsageControlCenter({
  investigation,
  providerHealth,
  providerInventory,
}: {
  investigation: Investigation | null;
  providerHealth: ProviderHealth | null;
  providerInventory: ProviderInventoryItem[];
}) {
  const [tab, setTab] = useState<Tab>('Providers');
  const [cards, setCards] = useState<ProviderCard[]>([]);
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [policies, setPolicies] = useState<Policies | null>(null);
  const [admin, setAdmin] = useState<AdminStatus | null>(null);
  const [adminToken, setAdminToken] = useState<string | null>(null);
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [providerFilter, setProviderFilter] = useState('');
  const [modelFilter, setModelFilter] = useState('');
  const [timeRange, setTimeRange] = useState('all');
  const [investigationFilter, setInvestigationFilter] = useState('');
  const [modelOptions, setModelOptions] = useState<Record<string, { id: string; display_name?: string }[]>>({});
  const [selectedModels, setSelectedModels] = useState<Record<string, string>>({});
  const [testResult, setTestResult] = useState<Record<string, unknown> | null>(null);
  const [setupProvider, setSetupProvider] = useState<ProviderCard | null>(null);

  const query = useMemo(() => {
    const params = new URLSearchParams({ time_range: timeRange });
    if (providerFilter) params.set('provider', providerFilter);
    if (modelFilter) params.set('model', modelFilter);
    if (investigationFilter.trim()) params.set('investigation_id', investigationFilter.trim());
    return params.toString();
  }, [investigationFilter, modelFilter, providerFilter, timeRange]);

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    setError(null);
    const [providerResult, usageResult, policyResult, adminResult] = await Promise.allSettled([
      request<ProviderCard[]>('/provider-control/providers'),
      request<Analytics>(`/provider-control/usage?${query}`),
      request<Policies>('/provider-control/policies'),
      request<AdminStatus>('/admin/status'),
    ]);
    if (providerResult.status === 'fulfilled') setCards(providerResult.value);
    else {
      setCards(providerInventory.map((item) => ({
        id: item.mode,
        label: item.label,
        type: item.mode === 'local_diagnostic' ? 'deterministic diagnostics' : 'language model',
        provider: item.provider,
        model: item.model,
        configured: item.configured,
        reachable: item.reachable,
        active: item.active,
        configuration_source: 'server environment',
        verification_status: item.reachable ? 'connected' : item.configured ? 'configured' : 'unconfigured',
        last_verified_at: null,
        last_inference_at: null,
        last_latency_ms: null,
        last_error: item.reason,
        requests: null,
        input_tokens: null,
        output_tokens: null,
        reason: item.reason,
      })));
      setError(`Provider control APIs are not available from the running backend yet. ${readableError(providerResult.reason)}`);
    }
    if (usageResult.status === 'fulfilled') setAnalytics(usageResult.value);
    else setAnalytics(null);
    if (policyResult.status === 'fulfilled') setPolicies(policyResult.value);
    else setPolicies(null);
    if (adminResult.status === 'fulfilled') setAdmin(adminResult.value);
    else setAdmin(null);
    setLoading(false);
  }, [providerInventory, query]);

  useEffect(() => { void load(); }, [load]);

  const adminRequest = useCallback(async <T,>(path: string, init?: RequestInit) => {
    if (!adminToken) throw new Error('Unlock administrator controls first.');
    try {
      return await request<T>(path, {
        ...init,
        headers: { ...init?.headers, Authorization: `Bearer ${adminToken}` },
      });
    } catch (cause) {
      const message = readableError(cause);
      if (message.startsWith('401') || message.includes('Administrator session expired')) {
        setAdminToken(null);
        setNotice('Administrator session expired. Unlock controls again to continue.');
      }
      throw cause;
    }
  }, [adminToken]);

  const login = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setBusy('login');
    try {
      const session = await request<{ token: string }>('/admin/session', {
        method: 'POST',
        body: JSON.stringify({ password }),
      });
      setAdminToken(session.token);
      setPassword('');
      setNotice('Administrator controls unlocked for this page session.');
    } catch (cause) {
      setError(readableError(cause));
    } finally {
      setBusy(null);
    }
  };

  const logout = async () => {
    if (!adminToken) return;
    try {
      await adminRequest('/admin/session', { method: 'DELETE' });
    } catch (cause) {
      setError(readableError(cause));
    } finally {
      setAdminToken(null);
    }
  };

  const runProviderAction = async (card: ProviderCard, action: 'connection-test' | 'inference-test') => {
    setBusy(`${card.id}-${action}`);
    setError(null);
    setTestResult(null);
    try {
      const result = await adminRequest<Record<string, unknown>>(
        `/provider-control/providers/${card.id}/${action}`,
        {
          method: 'POST',
          ...(action === 'inference-test' ? { body: JSON.stringify({ confirm: true }) } : {}),
        },
      );
      setTestResult(result);
      setNotice(`${card.label}: ${statusLabel(String(result.status ?? 'test completed'))}.`);
      await load(true);
    } catch (cause) {
      setError(readableError(cause));
    } finally {
      setBusy(null);
    }
  };

  const discoverModels = async (card: ProviderCard) => {
    setBusy(`${card.id}-models`);
    setError(null);
    try {
      const result = await adminRequest<{ models: { id: string; display_name?: string }[] }>(
        `/provider-control/providers/${card.id}/models`,
      );
      setModelOptions((current) => ({ ...current, [card.id]: result.models }));
      setSelectedModels((current) => ({ ...current, [card.id]: card.model ?? result.models[0]?.id ?? '' }));
    } catch (cause) {
      setError(readableError(cause));
    } finally {
      setBusy(null);
    }
  };

  const activate = async (card: ProviderCard) => {
    const model = selectedModels[card.id] ?? card.model ?? null;
    if (['gemini', 'openai', 'hybrid'].includes(card.id)
      && !window.confirm('Activating a cloud provider may send a short structured inference request and incur charges. Continue?')) return;
    setBusy(`${card.id}-activate`);
    setError(null);
    try {
      const result = await adminRequest<Record<string, unknown>>('/provider-control/active', {
        method: 'POST',
        body: JSON.stringify({
          provider: card.id,
          model,
          confirm_cloud: ['gemini', 'openai', 'hybrid'].includes(card.id),
        }),
      });
      setNotice(`${card.label} is active for new investigations. Existing runs remain pinned to their starting provider.`);
      setTestResult(result);
      await load(true);
    } catch (cause) {
      setError(readableError(cause));
    } finally {
      setBusy(null);
    }
  };

  const rollback = async () => {
    setBusy('rollback');
    setError(null);
    try {
      const result = await adminRequest<Record<string, unknown>>('/provider-control/rollback', { method: 'POST' });
      setNotice(`Rolled back to ${String(result.provider)} for new investigations.`);
      await load(true);
    } catch (cause) {
      setError(readableError(cause));
    } finally {
      setBusy(null);
    }
  };

  const savePolicies = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!policies) return;
    const form = new FormData(event.currentTarget);
    const numeric = [
      'max_llm_calls', 'max_provider_requests', 'max_model_tokens', 'max_model_input_tokens', 'max_model_output_tokens',
      'max_tool_calls', 'max_investigation_seconds', 'provider_retry_count', 'provider_timeout_seconds',
    ] as const;
    const body: Record<string, unknown> = {};
    for (const key of numeric) body[key] = Number(form.get(key));
    body.cloud_inference_enabled = form.get('cloud_inference_enabled') === 'on';
    setBusy('policies');
    setError(null);
    try {
      const updated = await adminRequest<Policies>('/provider-control/policies', {
        method: 'PUT',
        body: JSON.stringify(body),
      });
      setPolicies(updated);
      setNotice('Investigation policies updated for new investigations.');
    } catch (cause) {
      setError(readableError(cause));
    } finally {
      setBusy(null);
    }
  };

  const availableModels = Array.from(new Set(cards.map((item) => item.model).filter((value): value is string => Boolean(value))));

  return <>
    <div className="page-heading usage-control-heading">
      <div><div className="eyebrow">PROVIDERS · GOVERNANCE · TRANSPARENCY</div><h1>AI Provider &amp; Usage Control Center</h1><p>Manage server-configured providers, verify real inference, and inspect recorded usage without exposing credentials.</p></div>
      <div className="heading-action"><button className="primary-button" onClick={() => setSetupProvider({ id: 'new', label: 'AI provider', type: 'provider', provider: '', configured: false, active: false, configuration_source: 'server environment', verification_status: 'unconfigured' })}><Sparkles size={15} />+ Add AI Provider</button></div>
    </div>
    {error && <div className="connection-alert" role="alert"><AlertCircle size={16} /><div><strong>Control Center notice</strong><span>{error}</span></div><button className="text-button" onClick={() => void load()}>Retry <RefreshCw size={14} /></button></div>}
    {notice && <div className="usage-control-notice" role="status"><Check size={15} />{notice}<button type="button" aria-label="Dismiss notice" onClick={() => setNotice(null)}>×</button></div>}
    <section className="usage-admin-bar">
      <div className="usage-admin-copy"><span className={`usage-admin-dot ${adminToken ? 'is-unlocked' : ''}`} /><div><strong>{adminToken ? 'Administrator controls unlocked' : 'Read-only provider overview'}</strong><small>{admin?.enabled ? 'State changes and live tests require separate local administrator authentication.' : 'Set NEDQ_ADMIN_PASSWORD in the backend environment to enable protected controls.'}</small></div></div>
      {adminToken ? <button className="secondary-button" onClick={() => void logout()}><LockKeyhole size={14} />Lock controls</button>
        : admin?.enabled ? <form className="usage-admin-login" onSubmit={(event) => void login(event)}><label className="sr-only" htmlFor="usage-admin-password">Administrator password</label><input id="usage-admin-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" placeholder="Administrator password" required /><button className="secondary-button" type="submit" disabled={busy === 'login'}>{busy === 'login' ? 'Unlocking…' : 'Unlock controls'}</button></form>
          : <span className="usage-admin-disabled"><ShieldCheck size={14} />Controls disabled</span>}
    </section>
    <div className="usage-tabs" role="tablist" aria-label="Provider and usage sections">
      {tabs.map((item) => <button key={item} id={`usage-tab-${item.replaceAll(' ', '-')}`} role="tab" aria-selected={tab === item} className={tab === item ? 'selected' : ''} onClick={() => setTab(item)}>{item}</button>)}
    </div>

    {tab === 'Providers' && <section className="usage-provider-grid" aria-label="AI providers">
      {loading && !cards.length ? <div className="panel usage-control-empty"><span className="spinner" />Loading provider configuration…</div> : cards.map((card) => <article className="panel usage-provider-card" key={card.id}>
        <div className="usage-provider-heading"><div className="usage-provider-icon"><Sparkles size={17} /></div><div><h2>{card.label}</h2><small>{card.type}</small></div><span className={`usage-verification status-${card.verification_status}`}>{statusLabel(card.verification_status)}</span></div>
        <div className="usage-provider-model"><span>Selected model</span><strong>{show(card.model)}</strong></div>
        <div className="usage-provider-metrics"><div><span>Configuration</span><strong>{card.configured ? 'Configured' : 'Not configured'}</strong></div><div><span>Connection</span><strong>{card.reachable === true ? 'Connected' : card.reachable === false ? 'Unavailable' : 'Not tested'}</strong></div><div><span>Requests</span><strong>{show(card.requests)}</strong></div><div><span>Input / output tokens</span><strong>{show(card.input_tokens)} / {show(card.output_tokens)}</strong></div><div><span>Last verification</span><strong>{time(card.last_verified_at)}</strong></div><div><span>Last successful inference</span><strong>{time(card.last_inference_at)}</strong></div><div><span>Response latency</span><strong>{card.last_latency_ms == null ? 'Unavailable' : `${card.last_latency_ms.toFixed(2)} ms`}</strong></div></div>
        {(card.last_error || card.reason) && <p className="usage-provider-error"><AlertCircle size={13} />{card.last_error ?? card.reason}</p>}
        <div className="usage-provider-actions">
          <button className="secondary-button" onClick={() => setSetupProvider(card)}><KeyRound size={14} />Configure</button>
          <button className="secondary-button" disabled={!adminToken || Boolean(busy)} onClick={() => void runProviderAction(card, 'connection-test')}>Test Connection</button>
          {['ollama', 'gemini', 'openai', 'hybrid', 'huggingface_embeddings'].includes(card.id) && <button className="secondary-button" disabled={!adminToken || Boolean(busy)} onClick={() => void runProviderAction(card, 'inference-test')}>Test Inference</button>}
          {!['local_diagnostic', 'huggingface_embeddings'].includes(card.id) && <button className="secondary-button" disabled={!adminToken || Boolean(busy)} onClick={() => void discoverModels(card)}>{modelOptions[card.id] ? 'Refresh Models' : 'Select Model'} <ChevronDown size={13} /></button>}
          {!['huggingface_embeddings'].includes(card.id) && <button className="primary-button" disabled={!adminToken || Boolean(busy) || card.active} onClick={() => void activate(card)}>{card.active ? 'Active' : 'Set Active'}</button>}
        </div>
        {modelOptions[card.id] && <div className="usage-model-select"><label htmlFor={`model-${card.id}`}>Installed / available models</label><select id={`model-${card.id}`} value={selectedModels[card.id] ?? ''} onChange={(event) => setSelectedModels((current) => ({ ...current, [card.id]: event.target.value }))}>{modelOptions[card.id].map((model) => <option value={model.id} key={model.id}>{model.display_name ?? model.id}</option>)}</select><small>Activation validates model availability; structured output is verified with an explicit short inference before switching.</small></div>}
      </article>)}
    </section>}

    {tab === 'Model Routing' && <section className="usage-routing-grid">
      <div className="panel usage-control-panel"><div className="panel-heading"><div><h2>Investigation provider</h2><p>Provider selection applies only to newly accepted investigations.</p></div><Layers3 size={17} /></div><div className="usage-routing-current"><span>Currently selected</span><strong>{statusLabel(policies?.preferred_provider ?? providerHealth?.provider ?? 'Unavailable')}</strong><small>{cards.find((item) => item.active)?.model ?? providerHealth?.model ?? 'No model identifier reported'}</small></div><p className="usage-provider-note"><ShieldCheck size={15} />An investigation captures its provider/model when it starts. A later switch does not alter that run.</p><p className="usage-provider-note"><CircleHelp size={15} />Per-agent model routing is not implemented. Generative roles share the selected provider; embeddings use the independent MiniLM configuration.</p><button className="secondary-button" disabled={!adminToken || Boolean(busy)} onClick={() => void rollback()}><RotateCcw size={14} />Rollback previous provider</button></div>
      <div className="panel usage-control-panel"><div className="panel-heading"><div><h2>Semantic embedding route</h2><p>Retrieval model is independent from incident generation.</p></div><Database size={17} /></div><div className="usage-routing-current"><span>Embedding provider</span><strong>{cards.find((item) => item.id === 'huggingface_embeddings')?.label ?? 'Unavailable'}</strong><small>{cards.find((item) => item.id === 'huggingface_embeddings')?.model ?? 'Model status unavailable'}</small></div><p className="usage-provider-note">Hugging Face MiniLM performs local text embeddings. It is not a generative language model and does not answer diagnoses.</p></div>
    </section>}

    {tab === 'Usage Analytics' && <div className="usage-analytics">
      <div className="panel usage-filter-bar"><label>Time period<select value={timeRange} onChange={(event) => setTimeRange(event.target.value)}><option value="current_session">Current session</option><option value="today">Today</option><option value="last_7_days">Last seven days</option><option value="all">All recorded investigations</option></select></label><label>Provider<select value={providerFilter} onChange={(event) => setProviderFilter(event.target.value)}><option value="">All providers</option>{cards.map((card) => <option key={card.id} value={card.id}>{card.label}</option>)}</select></label><label>Model<select value={modelFilter} onChange={(event) => setModelFilter(event.target.value)}><option value="">All models</option>{availableModels.map((model) => <option key={model} value={model}>{model}</option>)}</select></label><label>Investigation ID<input value={investigationFilter} onChange={(event) => setInvestigationFilter(event.target.value)} placeholder="Optional exact ID" /></label><button className="secondary-button" onClick={() => void load()}><RefreshCw size={14} />Apply filters</button></div>
      <div className="usage-summary-grid">
        <Metric label="Input tokens" value={analytics?.totals.input_tokens} note="Provider-reported" icon={Activity} />
        <Metric label="Output tokens" value={analytics?.totals.output_tokens} note="Provider-reported" icon={Zap} />
        <Metric label="Provider requests" value={analytics?.totals.provider_requests} note="Successful + failed when measured" icon={Sparkles} />
        <Metric label="Engine model steps" value={analytics?.totals.internal_llm_calls} note="Not equal to provider HTTP requests" icon={Layers3} />
        <Metric label="Tool calls" value={analytics?.totals.tool_calls} note="Registered read-only tools" icon={Database} />
        <Metric label="Mean model latency" value={analytics?.totals.mean_latency_ms == null ? null : `${analytics.totals.mean_latency_ms} ms`} note="Provider request time only" icon={Clock3} />
        <Metric label="Failed requests" value={analytics?.totals.failed_requests} note="Unavailable if not captured" icon={AlertCircle} />
        <Metric label="Fallbacks" value={analytics?.totals.fallback_count} note="Explicit degraded runs" icon={RotateCcw} />
      </div>
      <div className="usage-chart-grid">
        <ChartPanel title="Token usage over time" subtitle="Provider-reported tokens"><ResponsiveContainer width="100%" height={220}><LineChart data={analytics?.charts.tokens_over_time ?? []}><CartesianGrid stroke="#edf0f4" vertical={false} /><XAxis dataKey="date" /><YAxis /><Tooltip /><Line type="monotone" dataKey="input_tokens" stroke="#356bea" name="Input" isAnimationActive={false} /><Line type="monotone" dataKey="output_tokens" stroke="#45a987" name="Output" isAnimationActive={false} /></LineChart></ResponsiveContainer></ChartPanel>
        <ChartPanel title="Provider usage distribution" subtitle="Investigations and request volume"><ResponsiveContainer width="100%" height={220}><BarChart data={analytics?.charts.provider_distribution ?? []}><CartesianGrid stroke="#edf0f4" vertical={false} /><XAxis dataKey="provider" /><YAxis /><Tooltip /><Bar dataKey="requests" fill="#356bea" name="Requests" isAnimationActive={false} /></BarChart></ResponsiveContainer></ChartPanel>
        <ChartPanel title="Model request latency" subtitle="Only recorded provider request measurements"><ResponsiveContainer width="100%" height={220}><BarChart data={analytics?.charts.latency ?? []}><CartesianGrid stroke="#edf0f4" vertical={false} /><XAxis dataKey="investigation_id" hide /><YAxis /><Tooltip /><Bar dataKey="latency_ms" fill="#ef9b49" name="Mean latency (ms)" isAnimationActive={false} /></BarChart></ResponsiveContainer></ChartPanel>
        <ChartPanel title="Registered tool usage" subtitle="Observed tool history, not estimated activity"><ResponsiveContainer width="100%" height={220}><BarChart data={analytics?.charts.tool_usage ?? []} layout="vertical"><CartesianGrid stroke="#edf0f4" horizontal={false} /><XAxis type="number" /><YAxis type="category" dataKey="tool" width={130} /><Tooltip /><Bar dataKey="calls" fill="#45a987" name="Calls" isAnimationActive={false} /></BarChart></ResponsiveContainer></ChartPanel>
        <ChartPanel title="Successful versus failed requests" subtitle="Failures remain unavailable for older runs"><ResponsiveContainer width="100%" height={220}><BarChart data={analytics?.charts.request_outcomes ?? []}><CartesianGrid stroke="#edf0f4" vertical={false} /><XAxis dataKey="outcome" /><YAxis /><Tooltip /><Bar dataKey="requests" fill="#356bea" name="Requests" isAnimationActive={false} /></BarChart></ResponsiveContainer></ChartPanel>
        <div className="panel usage-control-panel usage-measurement-note"><h2>Measurement boundaries</h2><p><strong>Internal engine model steps</strong> are provider-capable workflow stages. <strong>Provider requests</strong> count successful model responses plus recorded failed requests; a no-op action selector is not counted as a model step.</p><p>Local deterministic investigations, MiniLM embedding calls, and Digital Twin simulation operations are reported separately. Embedding call totals show Unavailable because they are not persisted per investigation.</p><div className="usage-category-list"><span>Local deterministic investigations <strong>{show(analytics?.totals.local_deterministic_investigations)}</strong></span><span>Embedding calls <strong>{show(analytics?.totals.embedding_calls)}</strong></span><span>Simulation operations <strong>{show(analytics?.totals.simulation_operations)}</strong></span></div></div>
      </div>
      <div className="panel usage-history-table"><div className="panel-heading"><div><h2>Recorded investigations</h2><p>Showing up to 500 matching records.</p></div><span>{show(analytics?.totals.investigations)} runs</span></div><div className="usage-table-scroll"><table><thead><tr><th>Investigation</th><th>Provider / model</th><th>Status</th><th>Tokens in / out</th><th>Provider requests</th><th>Engine steps</th><th>Tools</th></tr></thead><tbody>{analytics?.investigations.map((row) => <tr key={row.id}><td>{row.id}<small>{time(row.created_at)}</small></td><td>{row.provider ?? row.mode}<small>{row.model ?? 'No model'}</small></td><td>{statusLabel(row.status ?? 'unknown')}</td><td>{show(row.input_tokens)} / {show(row.output_tokens)}</td><td>{show(row.provider_requests)}</td><td>{show(row.internal_llm_calls)}</td><td>{show(row.tool_calls)}</td></tr>)}</tbody></table>{!analytics?.investigations.length && <p className="usage-table-empty">{loading ? 'Loading usage records…' : 'No matching investigations.'}</p>}</div></div>
      {investigation && <div className="panel usage-selected-investigation"><div className="panel-heading"><div><h2>Selected investigation</h2><p>{investigation.id} · {investigation.model ?? investigation.mode}</p></div><span>{statusLabel(investigation.status)}</span></div><div className="usage-category-list"><span>Input tokens <strong>{show(investigation.token_usage.input)}</strong></span><span>Output tokens <strong>{show(investigation.token_usage.output)}</strong></span><span>Recorded provider requests <strong>{show(investigation.token_usage.requests)}</strong></span><span>Internal engine steps <strong>{show(investigation.llm_calls)}</strong></span><span>Tool calls <strong>{show(investigation.tool_calls)}</strong></span></div></div>}
    </div>}

    {tab === 'Connection Tests' && <section className="panel usage-control-panel"><div className="panel-heading"><div><h2>Provider verification</h2><p>Connection checks do not mark a generative model inference-verified.</p></div><ShieldCheck size={17} /></div><div className="usage-test-list">{cards.map((card) => <div className="usage-test-row" key={card.id}><div><strong>{card.label}</strong><small>{card.model ?? card.type} · {statusLabel(card.verification_status)}</small></div><button className="secondary-button" disabled={!adminToken || Boolean(busy)} onClick={() => void runProviderAction(card, 'connection-test')}>Test Connection</button>{['ollama', 'gemini', 'openai', 'hybrid', 'huggingface_embeddings'].includes(card.id) && <button className="primary-button" disabled={!adminToken || Boolean(busy)} onClick={() => void runProviderAction(card, 'inference-test')}>Test Inference</button>}</div>)}</div>{testResult && <div className="usage-test-result"><div><Check size={15} />Latest actual test result</div><pre>{JSON.stringify(testResult, null, 2)}</pre></div>}<p className="usage-provider-note"><CircleHelp size={15} />Cloud inference tests send a small synthetic structured request and may incur charges. No real shipment data or expected diagnosis is included.</p></section>}

    {tab === 'Policies & Budgets' && <section className="panel usage-control-panel"><div className="panel-heading"><div><h2>Investigation policies</h2><p>Validated server-side limits apply to new investigations.</p></div><ShieldCheck size={17} /></div>{policies ? <form className="usage-policy-form" onSubmit={(event) => void savePolicies(event)}>
      <NumberField label="Maximum model steps" name="max_llm_calls" value={policies.max_llm_calls} min={1} max={50} />
      <NumberField label="Maximum reserved provider attempts" name="max_provider_requests" value={policies.max_provider_requests} min={1} max={100} />
      <NumberField label="Maximum total model tokens" name="max_model_tokens" value={policies.max_model_tokens} min={1} max={2000000} />
      <NumberField label="Maximum input tokens" name="max_model_input_tokens" value={policies.max_model_input_tokens} min={1} max={1000000} />
      <NumberField label="Maximum output tokens" name="max_model_output_tokens" value={policies.max_model_output_tokens} min={1} max={8192} />
      <NumberField label="Maximum read-only tool calls" name="max_tool_calls" value={policies.max_tool_calls} min={1} max={100} />
      <NumberField label="Investigation timeout (seconds)" name="max_investigation_seconds" value={policies.max_investigation_seconds} min={1} max={900} />
      <NumberField label="Provider retries" name="provider_retry_count" value={policies.provider_retry_count} min={0} max={3} />
      <NumberField label="Provider timeout (seconds)" name="provider_timeout_seconds" value={policies.provider_timeout_seconds} min={1} max={120} />
      <p className="usage-policy-note">Provider attempts are reserved conservatively at the configured retry limit before each model step, so unused retries still consume reserved capacity.</p>
      <label className="usage-policy-toggle"><input name="cloud_inference_enabled" type="checkbox" defaultChecked={policies.cloud_inference_enabled} /><span><strong>Enable cloud inference</strong><small>Disabling moves an active cloud provider to local deterministic mode for new investigations.</small></span></label>
      <div className="usage-policy-note"><p><strong>Preferred provider:</strong> {statusLabel(policies.preferred_provider)}</p><p><strong>Fallback:</strong> {policies.fallback_provider ? `${statusLabel(policies.fallback_provider)} (Hybrid mode only)` : 'No generic fallback is configured.'}</p><p>{policies.routing}</p><p>{policies.persistence}</p></div>
      <button className="primary-button" type="submit" disabled={!adminToken || Boolean(busy)}>{busy === 'policies' ? 'Saving…' : 'Save policies'}</button>
    </form> : <p className="usage-table-empty">Policy data is unavailable until the backend control API is enabled.</p>}</section>}

    {setupProvider && <div className="modal-scrim" onMouseDown={(event) => { if (event.target === event.currentTarget) setSetupProvider(null); }}><section className="signal-modal usage-setup-dialog" role="dialog" aria-modal="true" aria-labelledby="usage-setup-title"><div className="modal-top"><div><span className="eyebrow">SERVER-MANAGED CONFIGURATION</span><h2 id="usage-setup-title">{setupProvider.id === 'new' ? 'Add AI provider' : `Configure ${setupProvider.label}`}</h2></div><button className="icon-button" aria-label="Close configuration guide" onClick={() => setSetupProvider(null)}>×</button></div><p>Provider credentials remain in the backend environment. NEDQ does not accept, persist, or return API keys through this browser interface.</p><div className="usage-setup-guide"><KeyRound size={16} /><div><strong>Set server environment variables</strong><code>{setupVariables[setupProvider.id] ?? 'NEDQ_GEMINI_API_KEY / NEDQ_OPENAI_API_KEY and their model settings'}</code><small>Use your operating system’s secret manager or a protected environment file excluded from Git, then restart the backend. Never paste credentials here.</small></div></div><p className="usage-provider-note"><ShieldCheck size={15} />Administrator actions require NEDQ_ADMIN_PASSWORD, a trusted loopback origin, and an in-memory session. No browser storage is used.</p><div className="modal-actions"><button className="secondary-button" onClick={() => setSetupProvider(null)}>Close</button></div></section></div>}
  </>;
}

function Metric({ label, value, note, icon: Icon }: { label: string; value: unknown; note: string; icon: typeof Activity }) {
  return <div className="panel usage-card"><span className="usage-card-icon"><Icon size={16} /></span><span className="usage-card-label">{label}</span><strong>{show(value)}</strong><small>{note}</small></div>;
}

function ChartPanel({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return <section className="panel usage-chart-panel"><div className="panel-heading"><div><h2>{title}</h2><p>{subtitle}</p></div></div>{children}</section>;
}

function NumberField({ label, name, value, min, max }: { label: string; name: string; value: number; min: number; max: number }) {
  return <label className="usage-policy-field">{label}<input name={name} type="number" min={min} max={max} defaultValue={value} required /></label>;
}
