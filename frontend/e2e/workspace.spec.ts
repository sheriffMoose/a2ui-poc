import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test, type Page } from '@playwright/test';
import { PORTS, start, stop, stopAll, track, type Agent } from './agents.ts';

// README prompt-5 demo script, steps 1-6, in LLM_MODE=mock, against four standalone agents.
test.describe.configure({ mode: 'serial' });
// E2E_SCREENSHOT_DIR=../docs/screenshots refreshes workspace-{light,error}.png at the README's size.
const SHOTS = process.env.E2E_SCREENSHOT_DIR;
if (SHOTS) test.use({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
let dir: string;
const db = () => join(dir, 'aml.db');
const AGENTS = Object.keys(PORTS) as Agent[];

test.beforeAll(async () => {
  test.setTimeout(120_000);
  dir = mkdtempSync(join(tmpdir(), 'aml-e2e-'));
  track((s) => s.dirs.push(dir));
  await Promise.all(AGENTS.map((a) => start(a, db())));
});
test.afterAll(async () => {
  await stopAll();
  rmSync(dir, { recursive: true, force: true });
});

// Records every panel that showed a skeleton, so "skeletons first" doesn't race the stream.
async function watchSkeletons(page: Page) {
  await page.addInitScript(() => {
    const seen = new Set<string>();
    (window as unknown as { skeletons: Set<string> }).skeletons = seen;
    new MutationObserver(() =>
      document
        .querySelectorAll('[aria-busy="true"]')
        .forEach((e) => seen.add(e.getAttribute('aria-label')!)),
    ).observe(document, { childList: true, subtree: true });
  });
}
const skeletons = (page: Page) =>
  page.evaluate(() => [...(window as unknown as { skeletons: Set<string> }).skeletons].sort());

const heading = (page: Page, name: string) => page.getByRole('heading', { name, exact: true });

const PANELS = ['Screening', 'KYC profile', 'Adverse media', 'Counterparty network', 'Disposition'];

async function panelsArrive(page: Page, panels = PANELS) {
  for (const name of panels) await expect(heading(page, name)).toBeVisible();
  await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
}

type AuditRow = { action: string; owning_agent: string; reason: string | null };

/** Clicks "Export audit trail" (a download) and returns the parsed JSON. */
async function auditTrail(page: Page, caseId: string): Promise<AuditRow[]> {
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('link', { name: 'Export audit trail' }).click(),
  ]);
  expect(download.suggestedFilename()).toBe(`audit-${caseId}.json`);
  return JSON.parse(readFileSync((await download.path())!, 'utf-8'));
}

test('workspace demo script', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  await watchSkeletons(page);

  // 1. Open case 2: every panel shows a skeleton, then its agent's surface streams in.
  await page.goto('/workspace/CASE-002');
  await panelsArrive(page);
  await expect(heading(page, 'Trade payments to a shipping counterparty')).toBeVisible();
  expect(await skeletons(page)).toEqual(
    [
      'orchestrator-summary',
      'screening',
      'kyc',
      'adverse_media',
      'orchestrator-network',
      'orchestrator-disposition',
    ]
      .map((p) => `Loading ${p}-CASE-002`)
      .sort(),
  );

  // 2. The red (hit) network node is the screening hit; clicking it drills into its transactions.
  await expect(
    heading(page, 'Counterparty Corvane Shipping Ltd vs Synthetic Sanctions List'),
  ).toBeVisible();
  await expect(page.getByRole('img', { name: /^Counterparty network: 4 nodes/ })).toBeVisible();
  await button('Corvane Shipping Ltd (hit)').click();
  await expect(page.getByText(/^Transactions with Corvane Shipping Ltd \(\d+\)$/)).toBeVisible();

  // Disposition is blocked while the hit is unadjudicated, even with a reason.
  const escalate = button('Escalate to SAR');
  await expect(page.getByText('Screening: 1 unadjudicated, 0 needs info.')).toBeVisible();
  await page.getByRole('textbox', { name: 'Disposition reason (required)' }).fill('Placeholder');
  await expect(escalate).toBeDisabled();
  await page.getByRole('textbox', { name: 'Disposition reason (required)' }).fill('');

  // 3. Adjudicate the hit as a True match with a reason (routed to screening, audited).
  await expect(button('True match')).toBeDisabled(); // reason required
  await page
    .getByRole('textbox', { name: 'Reason (required)', exact: true })
    .fill('Same vessel and address');
  await button('True match').click();
  await expect(page.getByText('0 of 1 hits unadjudicated, 0 needs info')).toBeVisible();
  await expect(page.getByText(/^Same vessel and address \(/)).toBeVisible();

  // 4. Mark both articles Relevant, then Escalate to SAR with a reason: allowed only now.
  // By title: nth() locators would shift as the panel re-renders after each click.
  for (const title of [
    'Port inspectors detain cargo linked to Corvane Shipping',
    'Regulator warns on front companies routing sanctioned freight',
  ]) {
    // The innermost element holding both the title and a Relevant button is that article.
    const article = page
      .locator('div')
      .filter({ has: heading(page, title) })
      .filter({ has: button('Relevant') })
      .last();
    await article.getByRole('button', { name: 'Relevant', exact: true }).click();
    await expect(article.getByText(/^Marked relevant \(/)).toBeVisible();
  }
  await expect(page.getByText(/^Marked relevant \(/)).toHaveCount(2);
  await expect(page.getByText('Screening: 0 unadjudicated, 0 needs info.')).toBeVisible();
  await expect(escalate).toBeDisabled(); // still no reason
  await page
    .getByRole('textbox', { name: 'Disposition reason (required)' })
    .fill('Counterparty is a sanctioned shipper; both articles adverse.');
  await expect(escalate).toBeEnabled();
  await escalate.click();
  await expect(escalate).toHaveCount(0); // decided: inputs hide, the decision shows read-only
  await expect(page.getByText('Escalate to SAR', { exact: true })).toBeVisible();
  // The sticky top bar would land mid-page in a full-page shot taken scrolled down.
  if (SHOTS) await page.evaluate(() => window.scrollTo(0, 0));
  if (SHOTS)
    await page.screenshot({
      path: join(SHOTS, 'workspace-light.png'),
      fullPage: true,
    });

  // 6 (case 2). Export the audit trail: each action routed to (and audited for) its owner.
  const audit2 = await auditTrail(page, 'CASE-002');
  const owner = (action: string) => audit2.find((r) => r.action === action)?.owning_agent;
  expect(owner('adjudicate_hit')).toBe('screening');
  expect(owner('mark_article')).toBe('adverse_media');
  expect(owner('disposition')).toBe('orchestrator');
  expect(audit2.find((r) => r.action === 'disposition')?.reason).toContain('sanctioned shipper');

  // 5. Stop adverse_media and open case 3: its error card with Retry, the other panels work.
  await stop('adverse_media');
  await page.getByRole('link', { name: 'CASE-003' }).click();
  await panelsArrive(page, ['Screening', 'KYC profile', 'Counterparty network', 'Disposition']);
  await expect(heading(page, 'Adverse media unavailable')).toBeVisible();
  await expect(page.getByText('The agent is unreachable (connection refused).')).toBeVisible();
  await expect(heading(page, 'Adverse media')).toHaveCount(0);
  // The sticky top bar would land mid-page in a full-page shot taken scrolled down.
  if (SHOTS) await page.evaluate(() => window.scrollTo(0, 0));
  if (SHOTS)
    await page.screenshot({
      path: join(SHOTS, 'workspace-error.png'),
      fullPage: true,
    });
  // Restart it and Retry: the panel replaces the card.
  await start('adverse_media', db());
  await button('Retry').click();
  await expect(heading(page, 'Adverse media')).toBeVisible();
  await expect(heading(page, 'Adverse media unavailable')).toHaveCount(0);

  // 6. Export the audit trail of case 3: the Retry is there.
  const audit3 = await auditTrail(page, 'CASE-003');
  expect(audit3.map((r) => r.action)).toContain('retry_agent');
  const all = [...audit2, ...audit3].map((r) => r.action);
  for (const action of ['adjudicate_hit', 'mark_article', 'disposition', 'retry_agent'])
    expect(all).toContain(action);
});

// main.py runs every agent in one process: the orchestrator's A2A calls to the specialists are
// real TCP requests back into the same server. Vite :5184 points at it (playwright.config.ts).
test('single process (main.py): CASE-002 panels all arrive', async ({ page }) => {
  await page.goto('http://localhost:5184/workspace/CASE-002');
  await panelsArrive(page);
  await expect(page.getByText(/unavailable/)).toHaveCount(0);
});
