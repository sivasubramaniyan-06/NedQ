import type { Dependencies, Incident, Investigation, Overview, Service, Signal, Usage } from './types';

const API_ROOT = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_ROOT}/api/v1${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json() as { detail?: string; message?: string };
      detail = body.detail ?? body.message ?? detail;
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
  investigation: (id: string) => request<Investigation>(`/investigations/${encodeURIComponent(id)}`),
  startInvestigation: (input: { signal_id?: string; signal?: { service: string; summary: string; observed_at?: string } }) =>
    request<Investigation>('/investigations', { method: 'POST', body: JSON.stringify(input) }),
  cancelInvestigation: (id: string) => request<Investigation>(`/investigations/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
};

export function isRunning(status?: string): boolean {
  return ['queued', 'running', 'investigating', 'pending'].includes((status ?? '').toLowerCase());
}

export function readableError(error: unknown): string {
  return error instanceof Error ? error.message : 'The request could not be completed.';
}
