import { expect, test } from '@playwright/test';

// README demo script, steps 1-5, in LLM_MODE=mock. Section order: who what when where why how summary.
const WHAT = 1;
const WHY = 4;

test('demo script', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const progress = (n: number) =>
    expect(page.getByText(`${n} / 7 sections approved`)).toBeVisible();

  // 1. Open case 1 (structuring): the agent drafts all 7 sections.
  await page.goto('/');
  await expect(page.getByText('SYNTHETIC DATA – POC')).toBeVisible();
  await page.getByRole('button', { name: 'CASE-001' }).click();
  await progress(0);
  await expect(button('Approve')).toHaveCount(7);

  // 2. What has an unsupported claim, so its Approve button is blocked.
  await expect(page.getByText('1 unsupported claim')).toBeVisible();
  await expect(button('Approve').nth(WHAT)).toBeDisabled();

  // 3. Regenerate it with "only use cited deposits": fully supported, so approve it.
  const dialog = page.getByRole('dialog');
  await button('Regenerate').nth(WHAT).click();
  await expect(button('Regenerate section')).toBeDisabled(); // empty instruction
  await dialog.getByLabel('Instruction').fill('only use cited deposits');
  await button('Regenerate section').click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText('1 unsupported claim')).toHaveCount(0);
  await button('Approve').nth(WHAT).click();
  await progress(1);

  // 4. Edit Why and approve it; the audit log's Diff button shows the diff.
  await button('Edit').nth(WHY).click();
  const why = dialog.getByLabel('Section text');
  await why.fill(`${await why.inputValue()} Reviewed by investigator.`);
  await button('Save edit').click();
  await expect(dialog).toHaveCount(0);
  await button('Approve').nth(WHY).click();
  await progress(2);
  await button('Diff').last().click();
  await expect(dialog.getByText(/\+Reviewed by investigator\./)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);

  // 5. Approve the rest, assemble the SAR, export the narrative and the audit trail.
  for (const [i, n] of [0, 2, 3, 5, 6].map((i, k) => [i, k + 3])) {
    await button('Approve').nth(i).click();
    await progress(n);
  }
  await button('Assemble SAR').click();
  await expect(page.getByText('SAR narrative – CASE-001')).toBeVisible();
  await expect(page.getByText('Reviewed by investigator.').last()).toBeVisible();
  // The audit card scrolls inside the rail and stays on the newest row.
  const newest = page.locator('.a2-rail strong', { hasText: /^assemble$/ });
  await expect(newest).toBeInViewport();
  if (process.env.E2E_SCREENSHOT) {
    await page.getByText('SAR narrative – CASE-001').evaluate((e) => e.scrollIntoView());
    await page.evaluate(() => window.scrollBy(0, -90)); // below the sticky top bar
    await page.screenshot({ path: process.env.E2E_SCREENSHOT });
  }

  // The Export menu stays open while its links are read.
  await button('Export').click();
  const download = async (link: string, type: string) => {
    const href = await page.getByRole('menuitem', { name: link }).getAttribute('href');
    const res = await page.request.get(href!);
    expect(res.status()).toBe(200);
    expect(res.headers()['content-type']).toContain(type);
    return res.text();
  };
  const md = await download('Export narrative (MD)', 'text/markdown');
  expect(md.match(/^## /gm)).toHaveLength(7);
  const doc = JSON.parse(await download('Export narrative (JSON)', 'application/json'));
  expect(doc.sections.map((s: { key: string }) => s.key)).toEqual([
    'who',
    'what',
    'when',
    'where',
    'why',
    'how',
    'summary',
  ]);
  const audit = JSON.parse(await download('Export audit trail', 'application/json'));
  expect(audit.map((r: { action: string }) => r.action)).toEqual(
    expect.arrayContaining(['draft', 'regenerate', 'edit', 'approve', 'assemble']),
  );
});
