import { expect, test, type Page } from '@playwright/test';

const created = '2026-11-02T13:00:00Z';
const signal = { id: 'sig-fixture', service: 'analytics', domain: 'semantic_integrity', severity: 'high', summary: 'Unexpected shipment destinations' };
const evidence = { id: 'ev-fixture', source: 'synthetic://fixture', tool: 'get_record_snapshot', kind: 'snapshot', retrieved_at: created, summary: 'Examined comparable shipments', supports: [], raw: { complete: true, source_records: [], processed_records: [] } };
const run = { id: 'inv-fixture', signal, created_at: created, status: 'completed', mode: 'local_diagnostic', evidence: [evidence], events: [], hypotheses: [], tool_calls: 1, llm_calls: 0, token_usage: {} };
const semantic = {
  status: 'violations', contract_version: 'logistics-v1', observed_at: created, count_match: true, identity_match: true,
  source_count: 100, processed_count: 100, affected_records: 20, affected_percent: 20,
  affected_fields: ['destination', 'region'], affected_regions: { west: 20 }, distribution: [
    { field: 'destination', category: 'Mumbai', source_count: 40, processed_count: 20, change_pp: -20 },
  ], findings: ['destination', 'region'].map((field, i) => ({
    rule_id: 'R0' + (i + 1), field, description: 'Check ' + field, severity: 'high', affected_records: 20,
    evidence_ids: [evidence.id], examples: [{ record: 'shipment-hash', expected: 'Delhi', observed: 'Mumbai' }],
  })), confidence: 'high', uncertainty: ['No initiating event established.'], evidence_ids: [evidence.id],
};
const agent = { role: 'semantic_integrity', status: 'completed', tool_calls: 1, llm_calls: 0, duration_ms: 100,
  retries: 0, tools: ['get_record_snapshot'], evidence_ids: [evidence.id], summary: 'Snapshot compared', token_usage: {} };
const history = { incident_id: 'previous', investigation_id: 'inv-reviewed', failure_domain: 'semantic_integrity', review_status: 'approved', similarity: 0.83,
  symptoms: 'Mismatched addresses', root_cause: 'Historical mapping mismatch', recommendation: 'Review prior contract',
  evidence_summary: 'Evidence was reviewed', validation_results: 'Prior simulation passed', timestamp: created,
  source: 'Prior advisory', model_version: 'keyword', embedding_version: 'fixture', comparison: 'Unconfirmed by current evidence.', current_evidence_ids: [] };
const intelligence = {
  investigation_id: run.id, status: 'review_ready', semantic_integrity: semantic, agents: [agent], memory: { matches: [history] },
  events: [
    { role: agent.role, status: 'running', at: created, summary: 'Finding snapshots' },
    { role: agent.role, status: 'collecting_evidence', at: created, tool: 'get_record_snapshot', summary: 'Retrieving snapshot' },
    { role: agent.role, status: 'completed', at: created, summary: 'Snapshot compared', evidence_ids: [evidence.id] },
  ],
};
const memory = { mode: 'keyword', indexed_count: 1, model: 'keyword', model_version: 'fixture', embedding_version: 'fixture', index_health: 'Ready', history: [] };
const measurement = { expected_records: 100, output_records: 100, corrupted_records: 20, incorrect_field_values: 40, error_rate: 0.2, field_recoveries: 0 };
const result = { status: 'completed', operation: 'business_rule_correction', validation_passed: true, evidence_ids: [evidence.id], provenance: 'isolated_simulation', duration_ms: 20, assumptions: [], limitations: [], coverage: 'complete', baseline: measurement, simulated: { ...measurement, corrupted_records: 0, error_rate: 0, field_recoveries: 40 }, message: 'Isolated copy complete' };
const advisory = {
  id: 'pkg-fixture', version: 1, created_at: created, incident_id: signal.id, investigation_id: run.id,
  summary: signal.summary, severity: 'high', failure_domain: signal.domain, affected_services: [signal.service],
  confidence: 'insufficient_evidence', root_cause: 'Unknown', supporting_evidence: [], contradicting_evidence: [], missing_information: [],
  counterevidence: [{ claim: 'Opposing observation', evidence_ids: [evidence.id] }],
  options: [], business_impact: {}, simulations: [], status: 'blocked', decisions: [], usage: {},
  blockers: ['Incomplete scope'], critic: { status: 'needs_evidence', findings: [], critical_contradictions: [], mode: 'deterministic' },
};

type Handler = (path: string, body: Record<string, unknown> | null, method: string) =>
  { json: unknown; status?: number } | undefined | Promise<{ json: unknown; status?: number } | undefined>;

// All writes in this suite are intercepted. No investigator, controller, model or index is changed.
async function fixture(page: Page, handle?: Handler) {
  const responses: Record<string, unknown> = {
    '/overview': { mode: 'local_diagnostic', connected_systems: 1, healthy_services: 0, active_incidents: 1,
      services: [], signals: [signal], investigations: [run], metric_series: [] },
    '/usage': { mode: 'local_diagnostic' }, '/monitor': { running: false, mode: 'manual' },
    '/provider': { state: 'local_diagnostic', configured: true }, '/dependencies': { nodes: [], edges: [] },
    '/signals': [signal], '/incidents': [signal], '/data-quality': { quality: {}, reconciliation: {}, reference_connected: true },
    '/investigations/inv-fixture': run, '/intelligence/inv-fixture': intelligence, '/memory': memory,
    '/approval-packages': [advisory], '/approval-packages/pkg-fixture/versions': [advisory],
    '/semantic-integrity': semantic, '/investigations/inv-fixture/simulate': result,
  };
  await page.route('**/api/v1/**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname.slice('/api/v1'.length);
    if (path.endsWith('/stream')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: done\ndata: {}\n\n' });
    const response = await handle?.(path, req.postDataJSON(), req.method());
    return route.fulfill(response ?? { json: responses[path] ?? [] });
  });
  await page.goto('/');
  await expect(page.getByText('Backend connected')).toBeAttached();
}
const tab = (page: Page, name: string) => page.getByRole('navigation').getByRole('button', { name }).click();

test('equal counts and IDs still show business failures and open matching evidence', async ({ page }) => {
  await fixture(page);
  await tab(page, 'Semantic Integrity');
  await expect(page.getByText('Matched', { exact: true })).toHaveCount(2);
  await expect(page.locator('.intel-stats')).toContainText('Violations');
  await expect(page.getByText('-20.00 pp')).toBeVisible();
  await page.getByLabel('Filter by field').selectOption('destination');
  await expect(page.locator('.rule-finding')).toHaveCount(1);
  await expect(page.locator('.rule-finding')).toContainText('Delhi');
  await expect(page.locator('.rule-finding')).toContainText(evidence.id);
  await page.getByLabel('Report source').selectOption(run.id);
  await page.getByRole('button', { name: 'Open evidence' }).click();
  await expect(page.locator('.evidence-card')).toContainText(evidence.id);
  await page.getByRole('button', { name: 'View sanitized payload' }).click();
  await expect(page.locator('.evidence-raw')).toContainText('source_records');
  await page.getByRole('button', { name: 'Hide sanitized payload' }).click();
  await page.getByLabel('Filter evidence').fill('unknown data');
  await expect(page.getByText('No matching evidence')).toBeVisible();
});

test('semantic loading, failed read, retry and missing recorded result', async ({ page }) => {
  let release: () => void = () => {};
  const pending = new Promise<void>(resolve => { release = resolve; });
  let fail = true;
  await fixture(page, async path => {
    if (path === '/semantic-integrity' && fail) {
      await pending;
      return { status: 503, json: { detail: 'Snapshot unreachable' } };
    }
    if (path === '/intelligence/inv-fixture') return { json: {} };
  });
  await tab(page, 'Semantic Integrity');
  await expect(page.getByText('Checking shipment integrity…')).toBeVisible();
  release();
  await expect(page.getByRole('alert')).toHaveText('Snapshot unreachable');
  fail = false;
  await page.getByRole('button', { name: 'Refresh', exact: true }).click();
  await expect(page.getByText('Shipment flow')).toBeVisible();
  await page.getByLabel('Report source').selectOption(run.id);
  await expect(page.getByText('No semantic report was recorded for this investigation.')).toBeVisible();
  await expect(page.getByText('Shipment flow')).toHaveCount(0);
});

test('graph exposes all nodes and replay reveals evidence only at its recorded step', async ({ page }) => {
  await fixture(page);
  await tab(page, 'Agent Control Room');
  const graph = page.getByRole('group', { name: 'Specialist graph' });
  await expect(graph.getByRole('button')).toHaveCount(15);
  const details = page.getByRole('region', { name: 'Node details' });
  for (const button of await graph.getByRole('button').all()) {
    await button.click();
    await expect(button).toHaveAttribute('aria-pressed', 'true');
    await expect(details.getByRole('heading', { level: 3 })).toHaveText((await button.innerText()).split('\n')[0]);
  }
  await graph.getByRole('button', { name: /Semantic integrity/ }).click();
  await expect(details).toContainText('100.0 ms');
  await page.getByRole('button', { name: 'Replay investigation' }).click();
  await expect(page.locator('.replay-bar')).toContainText('RECORDED REPLAY');
  await expect(details).not.toContainText(evidence.id);
  await expect(details).not.toContainText('get_record_snapshot');
  await page.getByRole('button', { name: 'Next event' }).click();
  await expect(details).toContainText('get_record_snapshot');
  await expect(details).not.toContainText(evidence.id);
  await page.getByRole('button', { name: 'Next event' }).click();
  await expect(details).toContainText(evidence.id);
  await details.getByText(/ev-fixture ·/).click();
  await expect(details.locator('pre')).toContainText('Examined comparable shipments');
  await page.getByRole('button', { name: 'Previous event' }).click();
  await page.getByRole('button', { name: 'Play replay' }).click();
  await page.getByRole('button', { name: 'Pause replay' }).click();
  await page.getByLabel('Replay step').press('Home');
  await expect(page.locator('.replay-bar')).toContainText('Step 1 of 3');
  await page.getByRole('button', { name: 'Exit replay' }).click();
  await expect(page.locator('.replay-bar')).toHaveCount(0);
});

test('memory separates recorded leads, keyword search, empty results and removal confirmation', async ({ page }) => {
  const writes: string[] = [];
  let queryBody: unknown = null;
  await fixture(page, (path, body, method) => {
    if (method !== 'GET') writes.push(method + ' ' + path);
    if (path === '/memory/search') {
      queryBody = body;
      return { json: { mode: 'keyword', results: body?.query === 'no match' ? [] : [history], latency_ms: 2 } };
    }
    if (path === '/memory/inv-reviewed') return { json: { deleted: true } };
    if (path === '/memory/rebuild') return { json: memory };
  });
  await tab(page, 'Incident Memory');
  await expect(page.getByText('Keyword fallback')).toBeVisible();
  await expect(page.getByText('Unconfirmed by current evidence.')).toBeVisible();
  await page.getByRole('button', { name: 'Use current symptoms' }).click();
  await page.getByLabel('Failure domain').fill('semantic_integrity');
  await page.getByLabel('Top K').fill('3');
  await page.getByLabel('Min. score').fill('0.50');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByText('Search results')).toBeVisible();
  expect(queryBody).toEqual({ query: signal.summary, failure_domain: signal.domain, top_k: 3, threshold: 0.5, exclude_investigation_id: run.id });
  await expect(page.getByText('83.0% similarity')).toBeVisible();
  await page.getByText('Historical evidence and provenance').click();
  await expect(page.getByText('Evidence was reviewed')).toBeVisible();
  await page.getByRole('button', { name: 'Remove from index' }).click();
  await page.getByRole('button', { name: 'Cancel' }).click();
  expect(writes).toEqual(['POST /memory/search']);
  await page.getByRole('button', { name: 'Remove from index' }).click();
  await page.getByRole('button', { name: 'Confirm removal' }).click();
  await expect(page.getByRole('status')).toContainText('Removed from the local search index');
  await page.getByLabel('Symptoms').fill('no match');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByText('No matches.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Recorded leads' }).click();
  await page.getByRole('button', { name: 'Rebuild local index' }).click();
  await expect(page.getByRole('status')).toContainText('Local incident index rebuilt');
  expect(writes).toEqual(['POST /memory/search', 'DELETE /memory/inv-reviewed', 'POST /memory/search', 'POST /memory/rebuild']);
});

test('simulation validates registered inputs and compares isolated outcomes', async ({ page }) => {
  const operations: unknown[] = [];
  await fixture(page, (path, body) => {
    if (path.endsWith('/simulate')) {
      operations.push(body);
      return { json: result };
    }
  });
  await tab(page, 'Simulation Lab');
  await expect(page.getByRole('combobox', { name: 'Operation', exact: true }).locator('option')).toHaveCount(14);
  await page.getByRole('combobox', { name: 'Operation', exact: true }).selectOption('transformation_filter_correction');
  await page.getByLabel('Observed field').fill('region');
  await page.getByLabel('Eligible values').fill('{}');
  await page.getByRole('button', { name: 'Run simulation' }).click();
  await expect(page.getByRole('alert')).toContainText('JSON array');
  expect(operations).toEqual([]);
  await page.getByRole('combobox', { name: 'Operation', exact: true }).selectOption('business_rule_correction');
  await page.getByRole('button', { name: 'Run simulation' }).click();
  await expect(page.getByRole('heading', { name: 'Candidate comparison' })).toBeVisible();
  await expect(page.getByRole('row', { name: /Error rate/ })).toContainText('20.00%');
  await expect(page.getByRole('row', { name: /Field recoveries/ })).toContainText('40');
  expect(operations).toEqual([{ operation: 'business_rule_correction' }]);
});

test('blocked advisory disallows approval, carries revision and rejects stale versions', async ({ page }) => {
  let record = { ...advisory };
  let decision = '';
  await fixture(page, (path, body) => {
    if (path === '/approval-packages') return { json: [record] };
    if (path.endsWith('/decisions')) {
      decision = String(body?.action);
      if (body?.version === 2) return { status: 409, json: { detail: 'Stale advisory version' } };
      record = { ...record, status: 'revision_requested' };
      return { json: record };
    }
    if (path.endsWith('/revision')) {
      record = { ...record, version: 2, status: 'blocked' };
      return { json: record };
    }
  });
  await tab(page, 'Approval Center');
  await expect(page.getByText('Opposing observation', { exact: false })).toBeVisible();
  await page.getByLabel('Reviewer').fill('Fixture');
  await expect(page.getByRole('button', { name: 'Approve advisory' })).toBeDisabled();
  await page.getByLabel('Comment').fill('Verify shipment identity');
  await page.getByRole('button', { name: 'Request revision' }).click();
  await expect(page.getByRole('button', { name: 'Create revised version' })).toBeVisible();
  expect(decision).toBe('request_revision');
  await page.getByLabel('Comment').fill('Review again');
  await page.getByRole('button', { name: 'Create revised version' }).click();
  await expect(page.locator('.print-advisory')).toContainText('Version 2');
  await page.getByRole('button', { name: 'Reject', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Stale advisory version');
  expect(decision).toBe('reject');
});

test('disconnected providers and partial failures do not show active live inference', async ({ page }) => {
  await fixture(page, path => {
    if (path === '/provider') return { json: { state: 'hybrid', configured: true, reachable: false } };
    if (path === '/monitor') return { status: 503, json: { detail: 'Unavailable' } };
  });
  await expect(page.locator('.mode-tag')).toHaveText('DEGRADED');
  await expect(page.getByRole('alert')).toContainText('monitor');
  await tab(page, 'Live monitor');
  await expect(page.getByText('Hybrid degraded')).toBeVisible();
  await expect(page.getByText('Monitor unavailable')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Manual' })).toHaveCount(0);
});


test('manual investigation, cancellation and report download follow API truth', async ({ page }) => {
  let status = 'investigating';
  let signalRequest: unknown;
  await fixture(page, (path, body, method) => {
    if (path === '/investigations' && method === 'POST') {
      signalRequest = body?.signal;
      return { json: { ...run, status } };
    }
    if (path === '/investigations/inv-fixture/cancel' && method === 'POST') {
      status = 'cancelled';
      return { json: { status } };
    }
    if (path === '/investigations/inv-fixture' || path === '/reports/inv-fixture') return { json: { ...run, status } };
  });
  await tab(page, 'Investigations');
  await page.getByRole('button', { name: 'Submit a signal' }).click();
  await page.getByLabel('Service name').fill(signal.service);
  await page.getByLabel('Observed signal').fill(signal.summary);
  await page.locator('form').getByRole('button', { name: 'Start investigation' }).click();
  await page.getByRole('button', { name: 'Cancel investigation' }).click();
  expect(signalRequest).toMatchObject({ service: signal.service, summary: signal.summary });
  await expect(page.locator('.investigation-banner')).toContainText('Cancelled');
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download report' }).click();
  expect((await download).suggestedFilename()).toBe('nedq-inv-fixture-report.json');
});

test('monitor switching and copied demo commands stay separated from investigated systems', async ({ page }) => {
  let mode = 'manual';
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write']);
  await fixture(page, (path, body) => {
    if (path === '/monitor/mode') mode = String(body?.mode);
    if (path.startsWith('/monitor')) return { json: { running: true, mode } };
  });
  await tab(page, 'Live monitor');
  await page.getByRole('button', { name: 'Autonomous' }).click();
  await expect(page.getByRole('button', { name: 'Autonomous' })).toHaveAttribute('aria-pressed', 'true');
  expect(mode).toBe('autonomous');
  await tab(page, 'Demo mode');
  await page.getByRole('button', { name: 'Manual' }).click();
  await expect(page.getByRole('button', { name: 'Manual' })).toHaveAttribute('aria-pressed', 'true');
  expect(mode).toBe('manual');
  const port = new URL(page.url()).port;
  const expected = port === '15174' ? '18122' : port === '15173' ? '18101' : '8101';
  for (const [button, match] of [['Copy reset command', '/control/reset'], ['Copy fault command', 'missing_records'], ['Silent incorrect filter', 'incorrect_filter']]) {
    await page.getByRole('button', { name: new RegExp(button) }).click();
    await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toContain(match);
    const copied = await page.evaluate(() => navigator.clipboard.readText());
    expect(copied).toContain('http://127.0.0.1:' + expected + '/control/');
    expect(copied).toContain('$REFERENCE_CONTROL_TOKEN');
  }
});

test('overview fetch error can recover without reloading the page', async ({ page }) => {
  await fixture(page);
  let offline = true;
  await page.route('**/api/v1/overview', route => offline
    ? route.fulfill({ status: 503, json: { detail: 'Source unavailable' } })
    : route.fallback());
  await tab(page, 'Live monitor');
  await page.getByRole('button', { name: 'Refresh data' }).click();
  await expect(page.getByText('Unable to load live platform data')).toBeVisible();
  await expect(page.locator('.mode-tag')).toHaveText('CONNECTION ERROR');
  offline = false;
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.locator('.mode-tag')).toHaveText('LOCAL DIAGNOSTIC');
  await expect(page.locator('.connection-alert')).toHaveCount(0);
});
