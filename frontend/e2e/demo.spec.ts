import { expect, test } from '@playwright/test';

// README demo script, steps 1-5, in LLM_MODE=mock. Section order: who what when where why how summary.

test('demo script', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const progress = (n: number) =>
    expect(page.getByText(`Approved ${n}/7`, { exact: true })).toBeVisible();
  // A section: an item of the one HeroUI Accordion, found by its trigger (title first).
  const section = (title: string) =>
    page
      .locator('.accordion__item')
      .filter({ has: page.getByRole('button', { name: new RegExp(`^${title}\\b`) }) });
  const approveIn = (title: string) =>
    section(title).getByRole('button', { name: 'Approve', exact: true });
  const auditRow = (label: string) => page.locator('.a2-rail').getByText(label, { exact: true });

  // 1. Open case 1 (structuring) by its URL: the agent drafts all 7 sections, every item open.
  await page.goto('/');
  await expect(page).toHaveURL(/\/sar\/CASE-001$/);
  await expect(page.getByText('SYNTHETIC DATA – POC')).toBeVisible();
  await progress(0);
  await expect(page.getByLabel('Narrative')).toHaveCount(7);
  await expect(button('Generate SAR narrative')).toBeDisabled();
  // Its reason is a tooltip, not text under it.
  await expect(page.locator('.a2-sticky [data-validation]')).toHaveCount(0);
  await expect(page.locator('[title="Approve all 7 sections first."]')).toBeVisible();
  // Primary buttons: the label takes the button's (white) colour.
  const approve = approveIn('Who');
  const [buttonColor, labelColor] = await approve.evaluate((b) => [
    getComputedStyle(b).color,
    getComputedStyle(b.querySelector('.a2-md')!).color,
  ]);
  expect(labelColor).toBe(buttonColor);
  // Scrolled past its height, the case header sticks as one condensed line with the badge.
  await page.mouse.wheel(0, 1500);
  await expect(page.getByText('CASE-001 · Dana Whitfield · structuring')).toBeInViewport();
  await expect(page.getByText('Approved 0/7', { exact: true })).toBeInViewport();
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(page.getByRole('heading', { name: 'Dana Whitfield' })).toBeVisible();

  // 2. What has an unsupported claim, so its Approve button is blocked.
  await expect(section('What').getByText('1 unsupported claim')).toBeVisible();
  await expect(approveIn('What')).toBeDisabled();

  // 3. Regenerate What with "only use cited deposits": fully supported, approve it; it folds away
  // and only Regenerate stays in its footer.
  const dialog = page.getByRole('dialog');
  await section('What').getByRole('button', { name: 'Regenerate', exact: true }).click();
  await expect(button('Regenerate section')).toBeDisabled(); // empty instructions
  await dialog.getByLabel('Instructions').fill('only use cited deposits');
  await button('Regenerate section').click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText('1 unsupported claim')).toHaveCount(0);
  await approveIn('What').click();
  await progress(1);
  await expect(page.getByRole('button', { name: /^What\b/, expanded: false })).toBeVisible();
  await expect(section('What').getByLabel('Narrative')).toBeHidden();
  await expect(approveIn('What')).toHaveCount(0);

  // 4. Edit Why inline and approve it with changes; the audit rail shows the edit and the approve,
  // and the Diff dialog shows the inserted words in both views.
  const why = section('Why').getByLabel('Narrative');
  await expect(approveIn('Why')).toBeEnabled();
  await why.fill(`${await why.inputValue()} Reviewed by investigator.`);
  await expect(approveIn('Why')).toBeDisabled(); // unsaved changes
  await section('Why').getByRole('button', { name: 'Approve with changes' }).click();
  await progress(2);
  await expect(auditRow('Edit · Why')).toBeVisible();
  await expect(auditRow('Approve · Why')).toBeVisible();
  await button('Diff').last().click();
  const inserted = dialog.locator('.a2-diff--insert');
  await expect(inserted).toContainText(['Reviewed by investigator.']); // suggested edits first
  await dialog.getByRole('button', { name: 'Side by side' }).click();
  await expect(dialog.locator('.a2-diff-side')).toBeVisible();
  await expect(inserted).toContainText(['Reviewed by investigator.']);
  await expect(dialog.getByText('Before', { exact: true })).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);

  // 5. Approve the rest, generate the SAR narrative from the sticky header (it shows in the case
  // card with the AI sparkle), export.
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
  await page.evaluate(() => window.scrollTo(0, 0)); // the full (not condensed) header shows it
  await expect(page.getByText('SAR narrative – CASE-001')).toBeVisible();
  await expect(page.locator('.a2-sticky').getByText(/Reviewed by investigator\./)).toBeVisible();
  // The narrative scrolls inside its capped box: the sections are still in view below it.
  await expect(button('Regenerate SAR narrative')).toBeEnabled(); // same assemble action
  await expect(page.locator('.accordion__trigger').first()).toBeInViewport();
  // The audit card fills the rail: its header stays, only its rows scroll, on the newest row.
  await expect(auditRow('Assemble')).toBeInViewport();
  await expect(page.locator('.a2-rail').getByText('Audit log', { exact: true })).toBeInViewport();
  const rows = page.locator('.a2-rail .a2-scroll-end');
  // The rows box stays inside the rail (it scrolls itself once rows overflow).
  const [box, rail] = [await rows.boundingBox(), await page.locator('.a2-rail').boundingBox()];
  expect(box!.y + box!.height).toBeLessThanOrEqual(rail!.y + rail!.height + 1);
  expect(await rows.evaluate((e) => getComputedStyle(e).overflowY)).toBe('auto');
  if (process.env.E2E_SCREENSHOT) await page.screenshot({ path: process.env.E2E_SCREENSHOT });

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

test('reject needs a reason, and notes for Other (rich text)', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  await page.goto('/sar/CASE-002');
  await expect(page.getByText('Approved 0/7', { exact: true })).toBeVisible();
  await button('Reject').first().click();
  const dialog = page.getByRole('dialog', { name: /^Reject / });
  await expect(button('Reject section')).toBeDisabled(); // no reason picked
  await dialog.getByRole('button', { name: /Reason/ }).click();
  await page.getByRole('option', { name: 'Other' }).click();
  await expect(dialog).toContainText('Notes are required for Other.'); // zero-width, overflows visibly
  await expect(button('Reject section')).toBeDisabled();
  const notes = dialog.getByRole('textbox', { name: 'Notes' });
  await notes.click();
  await page.keyboard.type('Duplicates the ');
  await dialog.getByRole('button', { name: 'Bold' }).click();
  await page.keyboard.type('How');
  await dialog.getByRole('button', { name: 'Bold' }).click();
  await page.keyboard.type(' section.');
  await button('Reject section').click();
  await expect(dialog).toHaveCount(0);
  const rail = page.locator('.a2-rail');
  await expect(rail.getByText('Reject · Who', { exact: true })).toBeInViewport();
  await expect(rail.locator('strong', { hasText: /^How$/ })).toBeVisible(); // bold, from Markdown
  await expect(rail.getByText(/other: Duplicates the/)).toBeVisible();
  // Finished: only Regenerate is left in its footer.
  await expect(page.getByRole('button', { name: /^Who\b/, expanded: false })).toBeVisible();
});

test('a case URL survives a reload', async ({ page }) => {
  await page.goto('/sar/CASE-003');
  await expect(page.getByRole('link', { name: 'CASE-003' })).toHaveAttribute(
    'aria-current',
    'page',
  );
  await expect(page.getByText('Approved 0/7', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page).toHaveURL(/\/sar\/CASE-003$/);
  await expect(page.getByText('Approved 0/7', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Narrative')).toHaveCount(7);
  await page.goto('/sar/NOPE');
  await expect(page.getByRole('alert')).toContainText('Unknown case NOPE');
});
