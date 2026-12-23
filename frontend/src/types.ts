export type Mode = 'local_diagnostic' | 'live_ai' | string;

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
  confidence?: number;
  duration_seconds?: number;
}

export interface InvestigationSummary {
  id: string;
  status: string;
  mode?: Mode;
  created_at: string;
  signal?: Signal;
  diagnosis?: Investigation['diagnosis'];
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
}

export interface Hypothesis {
  id: string;
  claim: string;
  status: string;
  confidence: number;
  evidence_ids: string[];
}

export interface InvestigationEvent {
  id: string;
  kind: string;
  message: string;
  created_at: string;
  evidence_id?: string;
}

export interface Evidence {
  id: string;
  source: string;
  kind: string;
  summary: string;
  retrieved_at: string;
  supports: string[];
  raw?: Record<string, unknown>;
}

export interface Diagnosis {
  root_cause: string;
  confidence: number;
  affected_services: string[];
  supporting_evidence_ids: string[];
  contradicting_evidence_ids: string[];
  missing_information: string[];
}

export interface Investigation {
  id: string;
  status: string;
  mode: Mode;
  created_at: string;
  signal?: Signal;
  hypotheses: Hypothesis[];
  events: InvestigationEvent[];
  evidence: Evidence[];
  diagnosis?: Diagnosis;
  tool_calls: number;
  token_usage: { input?: number; output?: number };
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
}

export type Page = 'Overview' | 'Live monitor' | 'Incidents' | 'Investigations' | 'Evidence explorer' | 'Dependency map' | 'Connected systems' | 'Usage' | 'Settings';
