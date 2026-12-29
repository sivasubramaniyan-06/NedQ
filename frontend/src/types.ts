export type Mode = 'local_diagnostic' | 'live_ai' | 'hybrid' | 'provider_unavailable' | string;

export interface Service {
  id: string;
  name: string;
  status: string;
  latency_ms: number;
  error_rate: number;
  updated_at: string;
}

export interface Signal {
  id: string;
  source: string;
  severity: string;
  service: string;
  domain: string;
  summary: string;
  observed_at: string;
  status: string;
}

export interface Incident extends Signal {
  confidence?: number | null;
  duration_seconds?: number;
}

export interface InvestigationSummary {
  id: string;
  status: string;
  mode?: Mode;
  created_at: string;
  signal?: Signal;
  diagnosis?: Investigation['diagnosis'];
  service?: string;
  root_cause?: string;
}

export interface MetricPoint {
  label: string;
  latency_ms: number;
  error_rate: number;
}

export interface Overview {
  mode: Mode;
  connected_systems: number;
  healthy_services: number;
  active_incidents: number;
  critical_incidents: number;
  services: Service[];
  signals: Signal[];
  investigations: InvestigationSummary[];
  metric_series: MetricPoint[];
  data_quality?: DataQuality;
}

export interface DataQuality {
  quality: Record<string, unknown>;
  reconciliation: Record<string, unknown>;
  reference_connected: boolean;
}

export interface EvaluationSummary {
  name: string;
  status: string;
  generated_at?: string | null;
  scenario_count?: number | null;
  metrics: Record<string, unknown>;
  engine_commit?: string | null;
  engine_tag?: string | null;
}

export interface ProviderInventoryItem {
  mode: string;
  label: string;
  provider: string;
  model?: string | null;
  configured: boolean;
  reachable?: boolean | null;
  reason?: string | null;
  active: boolean;
  verification_status?: string | null;
  last_verified_at?: string | null;
  last_inference_at?: string | null;
  last_latency_ms?: number | null;
  last_error?: string | null;
}

export interface Hypothesis {
  id: string;
  claim: string;
  status: string;
  confidence?: number | null;
  evidence_ids: string[];
  supporting_evidence_ids?: string[];
  contradicting_evidence_ids?: string[];
}

export interface InvestigationEvent {
  id: string;
  kind: string;
  stage?: string;
  message: string;
  created_at: string;
  evidence_id?: string;
  data?: Record<string, unknown>;
}

export interface Evidence {
  id: string;
  tool?: string;
  source: string;
  kind: string;
  summary: string;
  retrieved_at: string;
  supports: string[];
  raw?: Record<string, unknown>;
}

export interface Diagnosis {
  root_cause: string;
  confidence?: number | null;
  confidence_band?: string;
  affected_services: string[];
  supporting_evidence_ids: string[];
  contradicting_evidence_ids: string[];
  missing_information: string[];
  causal_chain?: { step?: string; claim: string; status: string; evidence_ids: string[] }[];
  explanation?: string;
}

export interface Investigation {
  intelligence?: { status?: string };
  id: string;
  status: string;
  mode: Mode;
  provider?: string | null;
  model?: string | null;
  created_at: string;
  signal?: Signal;
  hypotheses: Hypothesis[];
  events: InvestigationEvent[];
  evidence: Evidence[];
  diagnosis?: Diagnosis;
  tool_calls: number;
  llm_calls?: number;
  token_usage: { input?: number | null; output?: number | null; requests?: number };
  fallback_status?: 'active' | 'degraded' | 'inactive';
  fallback_reason?: string | null;
  duration_seconds?: number | null;
}

export interface Dependencies {
  nodes: { id: string; label: string; status: string }[];
  edges: { source: string; target: string }[];
}

export interface Usage {
  mode: Mode;
  provider?: string;
  model?: string;
  input_tokens?: number;
  output_tokens?: number;
  tool_calls?: number;
  fallback_status?: 'active' | 'degraded' | 'inactive';
  mean_latency_seconds?: number | null;
}

export interface ProviderHealth {
  state: 'live_ai' | 'local_diagnostic' | 'hybrid' | 'provider_unavailable' | string;
  provider: string;
  model?: string | null;
  configured: boolean;
  reachable?: boolean | null;
  reason?: string | null;
  verification_status?: 'unconfigured' | 'configured' | 'connected' | 'inference_verified' | 'degraded' | 'unavailable' | 'verification_expired' | null;
  last_verified_at?: string | null;
  last_inference_at?: string | null;
  last_latency_ms?: number | null;
  last_error?: string | null;
}

export interface MonitorSnapshot {
  mode: 'manual' | 'autonomous';
  running: boolean;
  interval_seconds: number;
  minimum_samples: number;
  last_check_at?: string | null;
  last_error?: string | null;
  check_count: number;
  active_signals: { signal_id: string; investigation_id?: string; service?: string; domain?: string; started_at: string; status: string }[];
}

export type Page = 'Semantic Integrity' | 'Incident Memory' | 'Overview' | 'Live monitor' | 'Incidents' | 'Investigations' | 'Evidence explorer' | 'Dependency map' | 'Evaluation' | 'Demo mode' | 'Connected systems' | 'Usage' | 'Settings' | 'Agent Control Room' | 'Simulation Lab' | 'Impact Intelligence' | 'Approval Center';
