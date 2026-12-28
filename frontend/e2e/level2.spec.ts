import { test, expect, type Page } from '@playwright/test';

const investigation = { id: 'inv-test', status: 'completed', created_at: '2026-12-23T10:00:00Z', service: 'analytics', signal: { service: 'analytics', summary: 'Record mismatch' } };
const metrics = { expected_records: 10, output_records: 8, recovered_records: 0, remaining_missing: 2, duplicate_records: 0, unexpected_records: 0, invalid_records: 0, contract_violations: 0, correctness_ratio: 0.8 };
const packageRecord = { id: 'pkg-test', version: 1, created_at: '2026-12-23T10:01:00Z', incident_id: 'sig-test', investigation_id: 'inv-test', summary: 'Record mismatch', severity: 'high', failure_domain: 'reconciliation', affected_services: ['analytics'], timeline: [], root_cause: 'Filter omitted records', causal_chain: [], confidence: 'medium', supporting_evidence: [{ id: 'ev-1' }], contradicting_evidence: [], missing_information: [], hypotheses: [], options: [{ id: 'filter', title: 'Review filter', rationale: 'Observed excluded records', evidence_ids: ['ev-1'], prerequisites: [], risks: ['Unexpected records'], side_effects: [], validation: [], success_criteria: [], rollback_triggers: [], rollback_considerations: [] }], recommended_option_id: 'filter', recommendation_justification: 'Evidence supports review', business_impact: {}, simulations: [], critic: { status: 'accepted', findings: [], critical_contradictions: [], evidence_ids: ['ev-1'], mode: 'local_diagnostic' }, usage: {}, status: 'pending', blockers: [], decisions: [] };

async function mockApi(page: Page) {
  let currentPackage = structuredClone(packageRecord);
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1', '');
    if (path.endsWith('/stream')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: done\ndata: {}\n\n' });
    if (path === '/overview') return route.fulfill({ json: { mode: 'local_diagnostic', connected_systems: 1, healthy_services: 2, active_incidents: 0, critical_incidents: 0, services: [], signals: [], investigations: [investigation], metric_series: [] } });
    if (path === '/dependencies') return route.fulfill({ json: { nodes: [{ id: 'analytics', label: 'Analytics', status: 'healthy' }, { id: 'source', label: 'Source', status: 'healthy' }], edges: [{ source: 'analytics', target: 'source' }] } });
    if (path === '/intelligence/inv-test') return route.fulfill({ json: { investigation_id: 'inv-test', status: 'completed', agents: [{ role: 'data_quality', status: 'completed', tools: ['reconcile_records'], evidence_ids: ['ev-1'], tool_calls: 1, llm_calls: 0, retries: 0, duration_ms: 20, summary: 'Compared records.' }], events: [{ role: 'data_quality', status: 'completed', at: '2026-12-23T10:00:00Z', summary: 'Compared records.' }], impact: { confirmed: [{ description: 'Record difference', value: { difference: 2 }, evidence_ids: ['ev-1'] }], estimated: [], potential: [], unknown: [], affected_services: ['analytics'] } } });
    if (path === '/approval-packages') return route.fulfill({ json: request.method() === 'POST' ? currentPackage : [currentPackage] });
    if (path === '/approval-packages/pkg-test/versions') return route.fulfill({ json: [currentPackage] });
    if (path === '/approval-packages/pkg-test/decisions') {
      const body = request.postDataJSON() as { version: number; action: string; reviewer: string; comment: string };
      if (body.version !== 1) return route.fulfill({ status: 409, json: { detail: 'Stale version' } });
      currentPackage = { ...currentPackage, status: 'approved', decisions: [{ action: body.action, reviewer: body.reviewer, comment: body.comment, created_at: '2026-12-23T10:02:00Z' }] };
      return route.fulfill({ json: currentPackage });
    }
    if (path === '/investigations/inv-test/simulate') return route.fulfill({ json: { status: 'completed', operation: 'missing_record_reconciliation', baseline: metrics, simulated: { ...metrics, output_records: 10, recovered_records: 2, remaining_missing: 0, correctness_ratio: 1 }, validation_passed: true, duration_ms: 12, evidence_ids: ['ev-1'], assumptions: ['Snapshot is complete'], limitations: ['Isolated only'], message: 'Measured in isolation', provenance: 'isolated_simulation', coverage: 'complete' } });
    if (path === '/provider') return route.fulfill({ json: { state: 'local_diagnostic', provider: 'local_diagnostic', configured: true } });
    if (path === '/data-quality') return route.fulfill({ json: { quality: {}, reconciliation: {}, reference_connected: true } });
    if (path === '/usage' || path === '/monitor') return route.fulfill({ json: {} });
    return route.fulfill({ json: [] });
  });
}

test('Level 2 control room and impact display recorded evidence', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await page.getByRole('button', { name: 'Agent Control Room' }).click();
  await expect(page.getByRole('heading', { name: 'Master orchestrator' })).toBeVisible();
  await expect(page.getByText('Compared records.').first()).toBeVisible();
  await page.getByRole('button', { name: 'Impact Intelligence' }).click();
  await expect(page.getByText('Record difference')).toBeVisible();
  await page.getByRole('button', { name: 'Inspect Analytics' }).click();
  await expect(page.getByText('analytics → source')).toBeVisible();
});

test('Level 2 simulation and human decision use API responses', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await page.getByRole('button', { name: 'Simulation Lab' }).click();
  await page.getByRole('button', { name: 'Run simulation' }).click();
  await expect(page.getByText('Measured in isolation')).toBeVisible();
  await expect(page.getByText('Remaining missing')).toBeVisible();
  await page.getByRole('button', { name: 'Approval Center' }).click();
  await expect(page.getByText('NEDQ is advisory only. Approval does not execute changes.')).toBeVisible();
  await page.getByLabel('Reviewer').fill('Reviewer');
  await page.getByLabel('Comment').fill('Reviewed evidence');
  await page.getByRole('button', { name: 'Approve advisory' }).click();
  await expect(page.getByText('Approve by Reviewer', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve advisory' })).toBeDisabled();
});
