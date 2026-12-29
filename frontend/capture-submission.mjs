import { chromium } from 'playwright';

const dashboard = 'http://127.0.0.1:15174';
const judge = 'http://127.0.0.1:18122';
const investigationId = 'inv-f06b6492';
const output = '/Users/sivaailab/Documents/ChatGPT/NedQ/docs/submission/screenshots';

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  deviceScaleFactor: 2,
});
const page = await context.newPage();

async function capture(name) {
  await page.waitForTimeout(700);
  await page.screenshot({
    path: `${output}/${name}.png`,
    fullPage: true,
    scale: 'css',
  });
}

async function navigate(label) {
  await page.getByRole('button', { name: label, exact: true }).click();
  await page.waitForTimeout(700);
}

await page.goto(dashboard, { waitUntil: 'networkidle' });
await capture('01-overview');

await navigate('Live monitor');
await capture('02-live-monitor');

await navigate('Agent Control Room');
const controlSelect = page.getByLabel('Investigation');
if (await controlSelect.count()) await controlSelect.selectOption(investigationId).catch(() => {});
await page.waitForTimeout(900);
await capture('03-agent-control-room');

await navigate('Investigations');
const recent = page.getByRole('button', { name: new RegExp(investigationId) });
if (await recent.count()) await recent.first().click();
await page.waitForTimeout(900);
await capture('04-root-cause-investigation');

await navigate('Evidence explorer');
const evidenceSelect = page.getByLabel('Investigation');
if (await evidenceSelect.count()) await evidenceSelect.selectOption(investigationId).catch(() => {});
await page.waitForTimeout(900);
await capture('05-evidence-explorer');

await navigate('Semantic Integrity');
await capture('06-semantic-integrity');

await navigate('Incident Memory');
await capture('07-incident-memory');

await navigate('Simulation Lab');
const simulationSelect = page.getByLabel('Investigation');
if (await simulationSelect.count()) await simulationSelect.selectOption(investigationId).catch(() => {});
await page.waitForTimeout(900);
await capture('08-digital-twin-simulation-lab');

await navigate('Impact Intelligence');
const impactSelect = page.getByLabel('Investigation');
if (await impactSelect.count()) await impactSelect.selectOption(investigationId).catch(() => {});
await page.waitForTimeout(900);
await capture('09-impact-intelligence');

await navigate('Approval Center');
const approvalSelect = page.getByLabel('Investigation');
if (await approvalSelect.count()) await approvalSelect.selectOption(investigationId).catch(() => {});
await page.waitForTimeout(900);
await capture('10-approval-center');

await page.goto(judge, { waitUntil: 'networkidle' });
await page.getByLabel('Controller token').fill('local-demo-control-token');
await page.getByRole('button', { name: 'Check status' }).click();
await page.waitForTimeout(900);
await capture('11-blind-judge-console');

const reveal = page.getByRole('button', { name: 'Reveal ground truth' });
if (await reveal.count()) {
  await reveal.click().catch(() => {});
  await page.waitForTimeout(900);
}
await capture('12-blind-challenge-results');

await browser.close();
