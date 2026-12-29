import { test, expect } from '@playwright/test';

test('dashboard loads real backend data', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Platform overview' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Platform summary' }).getByText('Connected systems', { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Platform summary' }).getByText('Record reconciliation', { exact: true })).toBeVisible();
});

test('evaluation and demo pages render saved reports and simulation controls', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Evaluation' }).click();
  await expect(page.getByRole('heading', { name: 'Evaluation' })).toBeVisible();
  await expect(page.getByText('Saved reports')).toBeVisible();

  await page.getByRole('button', { name: 'Demo mode' }).click();
  await expect(page.getByRole('heading', { name: 'Hackathon demo' })).toBeVisible();
  await expect(page.getByText('Controlled synthetic environment')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Refresh live state' })).toBeVisible();
});

test('usage page shows provider inventory and fallback accounting', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Usage' }).click();
  await expect(page.getByRole('heading', { name: 'AI Provider & Usage Control Center' })).toBeVisible();
  await expect(page.getByText('Read-only provider overview')).toBeVisible();
  await expect(page.getByText('Ollama', { exact: true })).toBeVisible();
});
