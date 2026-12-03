import { expect, test } from '@playwright/test';

// README demo script, steps 1-5, in LLM_MODE=mock. Section order: who what when where why how summary.

test('demo script', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const progress = (n: number) =>
    expect(page.getByText(`${n} / 7 sections approved`)).toBeVisible();
  // A section card, found by its heading (approved sections collapse, so no index positions).
  const section = (title: string) =>
    page.locator('.card', { has: page.getByRole('heading', { name: title, exact: true }) }).first();
  const approveIn = (title: string) =>
    section(title).getByRole('button', { name: 'Approve', exact: true });
  const auditRow = (action: string) =>
    page.locator('.a2-rail strong', { hasText: new RegExp(`^${action}$`) });

  // 1. Open case 1 (structuring): the agent drafts all 7 sections, every card open.
  await page.goto('/');
  await expect(page.getByText('SYNTHETIC DATA – POC')).toBeVisible();
  await page.getByRole('button', { name: 'CASE-001' }).click();
  await progress(0);
  await expect(page.getByLabel('Narrative')).toHaveCount(7);
  await expect(button('Generate SAR narrative')).toBeDisabled();
  // Scrolled past its height, the case header sticks as one condensed line.
  await page.mouse.wheel(0, 1500);
  await expect(
    page.getByText('CASE-001 · Dana Whitfield · structuring · 0 / 7 approved'),
  ).toBeInViewport();
  await expect(button('Generate SAR narrative')).toBeInViewport();
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(page.getByRole('heading', { name: 'Dana Whitfield' })).toBeVisible();

  // 2. What has an unsupported claim, so its Approve button is blocked.
  await expect(page.getByText('1 unsupported claim')).toBeVisible();
  await expect(approveIn('What')).toBeDisabled();

  // 3. Regenerate What with "only use cited deposits": fully supported, so approve it; it closes.
  const dialog = page.getByRole('dialog');
  await section('What').getByRole('button', { name: 'Regenerate', exact: true }).click();
  await expect(button('Regenerate section')).toBeDisabled(); // empty instructions
  await dialog.getByLabel('Instructions').fill('only use cited deposits');
  await button('Regenerate section').click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText('1 unsupported claim')).toHaveCount(0);
  await approveIn('What').click();
  await progress(1);
  await expect(section('What').getByLabel('Narrative')).toHaveCount(0); // collapsed
  await expect(page.getByRole('button', { name: /^What/, expanded: false })).toBeVisible();

  // 4. Edit Why inline and approve it with changes; the audit rail shows the edit and the approve.
  const why = section('Why').getByLabel('Narrative');
  await expect(approveIn('Why')).toBeEnabled();
  await why.fill(`${await why.inputValue()} Reviewed by investigator.`);
  await expect(approveIn('Why')).toBeDisabled(); // unsaved changes
  await section('Why').getByRole('button', { name: 'Approve with changes' }).click();
  await progress(2);
  await expect(auditRow('edit')).toBeVisible();
  await expect(auditRow('approve').last()).toBeVisible();
  await button('Diff').last().click();
  await expect(dialog.getByText(/\+Reviewed by investigator\./)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);

  // 5. Approve the rest, generate the SAR narrative from the sticky header, export.
  for (const [title, n] of [
    ['Who', 3],
    ['When', 4],
    ['Where', 5],
    ['How', 6],
    ['Summary', 7],
  ] as const) {
    await approveIn(title).click();
    await progress(n);
  }
  await button('Generate SAR narrative').click();
  await expect(page.getByText('SAR narrative – CASE-001')).toBeVisible();
  await expect(page.getByText('Reviewed by investigator.').last()).toBeVisible();
  // The audit card scrolls inside the rail and stays on the newest row.
  await expect(auditRow('assemble')).toBeInViewport();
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

test('reject needs a reason, and notes for Other', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  await page.goto('/');
  await page.getByRole('button', { name: 'CASE-002' }).click();
  await expect(page.getByText('0 / 7 sections approved')).toBeVisible();
  await button('Reject').first().click();
  const dialog = page.getByRole('dialog', { name: /^Reject / });
  await expect(button('Reject section')).toBeDisabled(); // no reason picked
  await dialog.getByRole('button', { name: /Reason/ }).click();
  await page.getByRole('option', { name: 'Other' }).click();
  await expect(dialog).toContainText('Notes are required for Other.'); // zero-width, overflows visibly
  await expect(button('Reject section')).toBeDisabled();
  await dialog.getByLabel('Notes').fill('Duplicates the How section.');
  await button('Reject section').click();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator('.a2-rail strong', { hasText: /^reject$/ })).toBeInViewport();
  await expect(page.getByText('other: Duplicates the How section.')).toBeVisible();
});
