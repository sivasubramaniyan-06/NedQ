import type { Dependencies, EvaluationSummary, Incident, Investigation, MonitorSnapshot, Overview, ProviderHealth, ProviderInventoryItem, Service, Signal, Usage, DataQuality } from './types';

const API_ROOT = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

export function apiUrl(path: string): string {
  return `${API_ROOT}/api/v1${path}`;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json() as { detail?: unknown; message?: unknown };
      const value = body.detail ?? body.message;
      if (value != null) detail = typeof value === 'string' ? value : JSON.stringify(value);
    } catch { /* The server returned no JSON error body. */ }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export const api = {
  overview: () => request<Overview>('/overview'),
  services: () => request<Service[]>('/services'),
  signals: () => request<Signal[]>('/signals'),
  incidents: () => request<Incident[]>('/incidents'),
  dependencies: () => request<Dependencies>('/dependencies'),
  usage: () => request<Usage>('/usage'),
  provider: () => request<ProviderHealth>('/provider'),
  monitor: () => request<MonitorSnapshot>('/monitor'),
  dataQuality: () => request<DataQuality>('/data-quality'),
  evaluations: () => request<EvaluationSummary[]>('/evaluations'),
  evaluation: (name: string) => request<Record<string, unknown>>(`/evaluations/${encodeURIComponent(name)}`),
  providers: () => request<ProviderInventoryItem[]>('/providers'),
  setMonitorMode: (mode: 'manual' | 'autonomous') => request<MonitorSnapshot>('/monitor/mode', { method: 'POST', body: JSON.stringify({ mode }) }),
  investigation: (id: string) => request<Investigation>(`/investigations/${encodeURIComponent(id)}`),
  startInvestigation: (input: { signal_id?: string; signal?: { service: string; summary: string; observed_at?: string } }) =>
    request<Investigation>('/investigations', { method: 'POST', body: JSON.stringify(input) }),
  cancelInvestigation: (id: string) => request<{ status: string }>(`/investigations/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  report: (id: string) => request<Record<string, unknown>>(`/reports/${encodeURIComponent(id)}`),
  investigationStream: (id: string) => new EventSource(`${API_ROOT}/api/v1/investigations/${encodeURIComponent(id)}/stream`),
};

export function isRunning(status?: string): boolean {
  return ['queued', 'running', 'investigating', 'pending', 'cancelling'].includes((status ?? '').toLowerCase());
}

export function readableError(error: unknown): string {
  return error instanceof Error ? error.message : 'The request could not be completed.';
}
