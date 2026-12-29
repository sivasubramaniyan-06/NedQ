export function label(value: string): string {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}
export function formatDate(value?: string | null): string {
  if (!value) return 'Unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}
export function display(value: unknown): string {
  if (value == null) return 'Unknown';
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

export type SemanticReport = {
  status: 'violations' | 'verified' | 'suspicious' | 'unavailable'
  contract_version: string | null | null
  source_count: number | null
  processed_count: number | null
  count_match: boolean | null
  identity_match: boolean | null
  affected_records: number | null
  affected_percent: number | null
  affected_fields: string[]
  affected_regions: Record<string, number>
  distribution: { field: string; category: string; source_count: number; processed_count: number; change_pp: number }[]
  findings: {
    rule_id: string; description: string; field: string; severity: string; affected_records: number
    examples: { record: string; expected: unknown; observed: unknown }[]
    evidence_ids: string[]
  }[]
  evidence_ids: string[]
  confidence: string | number | null
  uncertainty: string[]
  observed_at: string | null | null
}

export type MemoryMode = 'keyword' | 'huggingface' | 'disabled'
export type MemoryIndex = {
  mode: MemoryMode; model: string; model_version: string; embedding_version: string
  indexed_count: number; index_health: string
  history: { timestamp: string; mode: MemoryMode; latency_ms: number; result_count: number }[]
}
export type MemoryMatch = {
  incident_id: string; investigation_id: string; failure_domain: string; symptoms: string
  root_cause: string; recommendation: string; review_status: string; similarity: number
  validation_results: string; evidence_summary: string; source: string; timestamp: string
  model_version: string; embedding_version: string; comparison?: string; current_evidence_ids?: string[]
}
export type MemorySearch = { mode: MemoryMode; model: string; latency_ms: number; results: MemoryMatch[] }

export type Agent = {
  role: string; status: string; started_at?: string | null; completed_at?: string | null; duration_ms?: number | null
  tools: string[]; evidence_ids: string[]; tool_calls: number; llm_calls: number; retries: number; summary?: string
  model?: string | null; token_usage?: { input?: number | null; output?: number | null }
  spec?: { input_schema: string; output_schema: string; max_tool_calls: number; max_model_calls: number }
}
export type AgentEvent = { role: string; status: string; at: string; summary: string; evidence_ids?: string[]; tool?: string | null }
