import { test, expect, type Page } from '@playwright/test';

const pages = [
  ['Overview', 'Platform overview'], ['Live monitor'], ['Semantic Integrity'], ['Incidents'],
  ['Investigations', 'Investigation'], ['Evidence explorer'], ['Dependency map'], ['Agent Control Room'],
  ['Incident Memory'], ['Simulation Lab'], ['Impact Intelligence'], ['Approval Center'],
  ['Evaluation'], ['Demo mode', 'Hackathon demo'], ['Connected systems'], ['Usage', 'AI Provider & Usage Control Center'], ['Settings'],
];

async function navigate(page: Page, name: string, heading = name) {
  const menu = page.getByRole('button', { name: 'Open navigation' });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole('navigation').getByRole('button', { name: new RegExp('^' + name + '(?: |$)') }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(heading);
}

async function capture(page: Page, label: string) {
  const directory = process.env.NEDQ_SCREENSHOTS;
  if (!directory) return;
  await page.screenshot({
    path: directory + '/' + label.toLowerCase().replaceAll(' ', '-') + '.png',
    animations: 'disabled',
  });
}

for (const width of [1440, 390]) {
  test('all dashboard pages load and fit ' + width + 'px', async ({ page }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width, height: width === 390 ? 844 : 960 });
    const issues: string[] = [];
    page.on('pageerror', err => issues.push(err.message));
    page.on('console', msg => {
      if (['error', 'warning'].includes(msg.type())) issues.push(msg.text());
    });
    page.on('response', res => {
      if (res.status() >= 400) issues.push(String(res.status()) + ' ' + new URL(res.url()).pathname);
    });
    const overviewResponse = page.waitForResponse('**/api/v1/overview');
    await page.goto('/');
    const overview = await (await overviewResponse).json();
    await expect(page.getByText('Backend connected')).toBeAttached();
    const requested = process.env.NEDQ_CAPTURE_INVESTIGATION;
    const requestedMemory = process.env.NEDQ_CAPTURE_MEMORY;
    const recorded = overview.investigations.find((r: { id: string }) => requested && r.id === requested) ?? overview.investigations.find((r: { signal?: { domain?: string }; root_cause?: string }) =>
      r.signal?.domain === 'semantic_integrity' || r.root_cause?.includes('Destination mapping'));
    const chosen = recorded ?? overview.investigations[0];
    for (const [name, heading] of pages) {
      await test.step(name, async () => {
        await navigate(page, name, heading);
        if (name === 'Semantic Integrity') {
          if (recorded) await page.getByLabel('Report source').selectOption(recorded.id);
          await expect(page.getByText('Checking shipment integrity…')).toHaveCount(0);
          await expect(page.getByRole('button', { name: 'Refresh', exact: true })).toBeEnabled();
        }
        if (name === 'Investigations' && chosen) {
          const button = page.locator('.recent-investigation-item').first();
          if (await button.isVisible()) await button.click();
          await expect(page.locator('.investigation-banner')).toBeVisible();
        }
        if (name === 'Evidence explorer' && chosen) {
          await page.getByLabel('Investigation', { exact: true }).selectOption(chosen.id);
          await expect(page.locator('.evidence-count')).toHaveText(/^\d+ evidence items$/);
          await expect(page.getByText('Choose an investigation')).toHaveCount(0);
        }
        if (name === 'Incident Memory') {
          await expect(page.getByText('Retrieval mode')).toBeVisible();
          if (requestedMemory && overview.investigations.some((r: { id: string }) => r.id === requestedMemory)) {
            await page.getByRole('combobox', { name: 'Current investigation' }).selectOption(requestedMemory);
          }
          await expect(page.getByText('Loading recorded leads…')).toHaveCount(0);
        }
        if (['Agent Control Room', 'Simulation Lab', 'Impact Intelligence', 'Approval Center'].includes(name)) {
          if (chosen) await page.getByRole('combobox', { name: 'Investigation', exact: true }).selectOption(chosen.id);
          await expect(page.getByRole('button', { name: 'Refresh', exact: true })).toBeEnabled();
        }
        if (name === 'Impact Intelligence' && chosen) await expect(page.getByRole('heading', { name: 'Business impact' })).toBeVisible();
        if (name === 'Agent Control Room' && chosen) {
          await expect(page.getByRole('group', { name: 'Specialist graph' }).getByRole('button')).toHaveCount(15);
        }
        if (name === 'Approval Center' && width === 1440 && await page.locator('.print-advisory').isVisible()) {
          for (const format of ['JSON', 'HTML']) {
            const pending = page.waitForEvent('download');
            await page.getByRole('button', { name: 'Export ' + format }).click();
            const file = await pending;
            expect(file.suggestedFilename()).toContain('.' + format.toLowerCase());
            expect(await file.failure()).toBeNull();
            const content = await file.createReadStream();
            let text = '';
            for await (const chunk of content) text += chunk.toString();
            if (format === 'JSON') expect(JSON.parse(text).investigation_id).toBe(chosen.id);
            else expect(text).toContain(chosen.id);
          }
          await page.evaluate(() => window.scrollTo(0, 0));
        }
        if (name === 'Usage') await expect(page.getByText('Ollama', { exact: true })).toBeVisible();
        await expect(page.locator('.connection-alert, .action-error, [role=alert]')).toHaveCount(0);
        expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), name + ' overflow').toBeLessThanOrEqual(0);
        await capture(page, (width === 390 ? 'mobile-' : '') + name);
        if (width === 1440 && name === 'Agent Control Room' && chosen && await page.getByRole('button', { name: 'Replay investigation' }).isEnabled()) {
          const events = page.locator('.l2-timeline li').filter({ hasText: /Semantic Integrity.*Completed/i });
          if (await events.count()) {
            await events.first().getByRole('button', { name: /Replay step/ }).click();
            await expect(page.locator('.replay-bar')).toContainText('RECORDED REPLAY');
            await capture(page, 'Recorded replay');
            await page.getByRole('button', { name: 'Exit replay' }).click();
          }
        }
        if (width === 1440 && name === 'Simulation Lab' && await page.locator('.simulation-compare').count()) {
          await page.getByRole('heading', { name: 'Candidate comparison' }).evaluate(el => el.closest('section')?.scrollIntoView({ block: 'center' }));
          await capture(page, 'Candidate comparison');
        }
      });
    }
    expect(issues).toEqual([]);
  });
}

test('read-only navigation, filters, modal, telemetry refresh and reports', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('Backend connected')).toBeAttached();
  await page.getByRole('button', { name: 'Review incidents' }).click();
  await page.getByLabel('Search incidents').fill('does-not-match-a-real-signal');
  await page.getByLabel('Filter by severity').selectOption('low');
  await expect(page.getByText('No matching incidents')).toBeVisible();
  await page.getByLabel('Filter by severity').selectOption('all');
  await page.getByLabel('Search incidents').clear();
  await navigate(page, 'Investigations', 'Investigation');
  await page.getByRole('button', { name: 'Submit a signal' }).click();
  await expect(page.locator('form').getByRole('button', { name: 'Start investigation' })).toBeDisabled();
  await page.getByLabel('Service name').fill('synthetic-service');
  await page.getByLabel('Observed signal').fill('Inspect shipping metrics');
  await expect(page.locator('form').getByRole('button', { name: 'Start investigation' })).toBeEnabled();
  await page.getByRole('button', { name: 'Cancel' }).click();
  await page.getByRole('button', { name: 'Start investigation' }).click();
  await page.getByRole('button', { name: 'Close dialog' }).click();
  await navigate(page, 'Live monitor');
  const refresh = page.waitForResponse('**/api/v1/monitor');
  await page.getByRole('button', { name: 'Refresh data' }).click();
  expect((await refresh).ok()).toBeTruthy();
  await navigate(page, 'Demo mode', 'Hackathon demo');
  await page.getByRole('button', { name: 'Refresh live state' }).click();
  await navigate(page, 'Dependency map');
  for (const node of await page.locator('button.dependency-node').all()) {
    await node.click();
    await expect(node).toHaveClass(/dependency-selected/);
  }
  await navigate(page, 'Evaluation');
  for (const report of await page.locator('.evaluation-row').all()) {
    const name = (await report.locator('strong').textContent()) ?? '';
    const response = page.waitForResponse('**/api/v1/evaluations/' + name);
    await report.click();
    expect.soft((await response).ok(), 'Open report ' + name).toBeTruthy();
  }
});
