import { readFileSync } from 'node:fs';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { renderApp } from './test-utils';
import { sendToAgent } from './a2a';
import { symbolFor } from './catalog/icons';
import { badgeColor, badgeIcon } from './catalog/Text';
import { BASIC_CATALOG_ID, buildHeroCatalog, heroCatalog, heroImplementations } from './catalog';
import fixture from './fixtures/case-001.json';
import type { Editor } from '@tiptap/react';
import {
  A2uiSurface,
  createComponentImplementation,
  type ReactCatalogComponent,
} from '@a2ui/react';
import { MessageProcessor, type ProcessableMessage } from '@a2ui/web_core';
import { TextApi } from '@a2ui/web_core/catalogs/basic/v1';

vi.mock('./a2a', () => ({ sendToAgent: vi.fn(), AGENT_URL: 'http://agent.test' }));
const send = vi.mocked(sendToAgent);
afterEach(() => {
  cleanup();
  send.mockReset();
});

const surface = (components: object[]) => ({
  version: '1.0',
  createSurface: {
    surfaceId: 'sar-CASE-001',
    catalogId: 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json',
    components,
  },
});

const approveButtons = (container: HTMLElement) =>
  [...container.querySelectorAll('button')].filter((b) => b.textContent?.trim() === 'Approve');

it('renders basic components through HeroUI', async () => {
  send.mockResolvedValueOnce({
    a2ui: [
      surface([
        { id: 'root', component: 'Card', child: 'col' },
        { id: 'col', component: 'Column', children: ['title', 'btn'] },
        { id: 'title', component: 'Text', text: '# Title' },
        {
          id: 'btn',
          component: 'Button',
          child: 'label',
          variant: 'primary',
          action: { event: { name: 'approve' } },
        },
        { id: 'label', component: 'Text', text: 'Approve' },
      ]),
    ],
    text: '',
  });
  const { container, findByRole } = renderApp();
  expect(await findByRole('heading', { name: 'Title' })).toBeTruthy();
  await waitFor(() => expect(approveButtons(container)).toHaveLength(1));
  // HeroUI's Button carries its BEM classes; the stock web component does not.
  expect(approveButtons(container)[0].classList).toContain('button--primary');
  expect(container.querySelector('main .card')).not.toBeNull();
});

it('approve is disabled while a claim is unsupported', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  const { container } = renderApp();
  await waitFor(() => expect(approveButtons(container)).toHaveLength(7));
  const [who, what] = approveButtons(container); // who: unsupportedCount 0, what: 1
  expect(what.disabled).toBe(true);
  expect(who.disabled).toBe(false);
});

it('icon maps enum names to material symbols', () => {
  expect(symbolFor('refresh')).toBe('material-symbols:autorenew');
  expect(symbolFor('payment')).toBe('material-symbols:receipt_long');
  expect(symbolFor('nope')).toBeUndefined();
});

it('modal triggers never nest a button in a button', async () => {
  send.mockResolvedValue({ a2ui: [], text: '' });
  send.mockResolvedValueOnce({
    a2ui: [
      surface([
        { id: 'root', component: 'Column', children: ['m1', 'm2'] },
        // No Button in the trigger: the Modal makes the trigger its own button.
        { id: 'm1', component: 'Modal', trigger: 'r1', content: 'c1' },
        { id: 'r1', component: 'Row', children: ['i1', 't1'] },
        { id: 'i1', component: 'Icon', name: 'edit' },
        { id: 't1', component: 'Text', text: 'Edit' },
        { id: 'c1', component: 'Text', text: 'edit content' },
        // Buttons in the trigger: each opens the Modal after its own action.
        { id: 'm2', component: 'Modal', trigger: 'r2', content: 'c2' },
        { id: 'r2', component: 'Row', children: ['chip'] },
        { id: 'chip', component: 'Button', child: 'ct', action: { event: { name: 'show' } } },
        { id: 'ct', component: 'Text', text: 'TX-1' },
        { id: 'c2', component: 'Text', text: 'chip content' },
      ]),
    ],
    text: '',
  });
  const { container, findByRole } = renderApp();
  const edit = await findByRole('button', { name: 'Edit' });
  expect(container.querySelector('button button')).toBeNull();
  fireEvent.click(edit);
  expect((await findByRole('dialog')).textContent).toContain('edit content');
});

it('exports the implementations for catalogs with extra components', () => {
  const extra = { ...heroImplementations[0], name: 'Extra' };
  const c = buildHeroCatalog('https://example.com/x.json', [extra]);
  expect(c.id).toBe('https://example.com/x.json');
  expect([...c.components.keys()]).toEqual(expect.arrayContaining(['Text', 'Modal', 'Extra']));
  expect(heroCatalog.id).toBe(BASIC_CATALOG_ID);
});

const openFixture = (edit?: (dataModel: { audit: object[] }) => void) => {
  const open = structuredClone(fixture.open);
  edit?.(open[0].createSurface.dataModel as unknown as { audit: object[] });
  return open;
};

it('modal closes after save and restores on cancel', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { findAllByRole, findByRole, queryByRole } = renderApp();
  const editWho = async () => {
    fireEvent.click((await findAllByRole('button', { name: 'Regenerate' }))[0]);
    return (await findByRole('dialog')).querySelector('textarea')!;
  };
  let field = await editWho();
  const original = field.value;
  fireEvent.change(field, { target: { value: 'typed then cancelled' } });
  fireEvent.click(await findByRole('button', { name: 'Cancel' }));
  await waitFor(() => expect(queryByRole('dialog')).toBeNull());
  field = await editWho();
  expect(field.value).toBe(original);

  fireEvent.change(field, { target: { value: 'saved text' } });
  fireEvent.click(await findByRole('button', { name: 'Regenerate section' }));
  await waitFor(() =>
    expect(send).toHaveBeenLastCalledWith({
      a2ui: [
        {
          version: '1.0',
          action: expect.objectContaining({
            name: 'regenerate',
            context: expect.objectContaining({ sectionKey: 'who', instruction: 'saved text' }),
          }),
        },
      ],
    }),
  );
  await waitFor(() => expect(queryByRole('dialog')).toBeNull());
});

it('the narrative shows (in the case card) only once assembled', async () => {
  const withModel = () => ({
    ...surface([
      { id: 'root', component: 'Column', children: ['label', 'n'] },
      { id: 'label', component: 'Text', text: 'surface ready' },
      {
        id: 'n',
        component: 'Column',
        children: ['title', 'body'],
        '@metadata': { extensions: { showIf: '/assembled/markdown' } },
      },
      { id: 'title', component: 'Text', text: '## SAR narrative – CASE-001' },
      { id: 'body', component: 'Text', text: { '@path': '/assembled/body' } },
    ]),
  });
  const model = (markdown: string) => {
    const m = withModel();
    const body = markdown && 'Who did it.';
    return {
      ...m,
      createSurface: { ...m.createSurface, dataModel: { assembled: { markdown, body } } },
    };
  };
  send.mockResolvedValueOnce({ a2ui: [model('')], text: '' });
  const first = renderApp();
  await waitFor(() => expect(first.container.textContent).toContain('surface ready'));
  expect(first.container.textContent).not.toContain('SAR narrative –');
  cleanup();

  send.mockResolvedValueOnce({ a2ui: [model('# SAR narrative – CASE-001')], text: '' });
  const second = renderApp();
  await waitFor(() => expect(second.container.textContent).toContain('Who did it.'));
  expect(second.container.textContent).toContain('SAR narrative – CASE-001');
});

it('diff button only on rows with a diff', async () => {
  const open = openFixture((dm) => {
    // Too long for a word diff: the dialog shows the unified diff.
    Object.assign(dm.audit[0], {
      diff: '-old sentence.\n+new sentence.',
      hasDiff: true,
      unifiedOnly: true,
    });
  });
  send.mockResolvedValueOnce({ a2ui: open, text: '' });
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { findAllByRole, findByRole } = renderApp();
  await waitFor(async () =>
    expect(await findAllByRole('button', { name: 'Diff' })).toHaveLength(1),
  );
  fireEvent.click((await findAllByRole('button', { name: 'Diff' }))[0]);
  // The dialog is named by its first heading.
  const dialog = await findByRole('dialog', { name: 'Diff – Who' });

  await waitFor(() => expect(dialog.querySelector('pre')?.textContent).toContain('+new sentence.'));
});

it('the Diff dialog toggles suggested edits and side by side', async () => {
  const seg = (op: 'equal' | 'insert' | 'delete', text: string) => ({
    op,
    text,
    equal: op === 'equal',
    insert: op === 'insert',
    delete: op === 'delete',
  });
  const segments = [
    seg('equal', 'Paid '),
    seg('delete', 'cash'),
    seg('insert', '[cash](http://x/)'),
  ];
  const open = openFixture((dm) => {
    Object.assign(dm.audit[0], {
      diff: '-Paid cash\n+Paid [cash](http://x/)',
      hasDiff: true,
      hasSegments: true,
      diffSegments: segments,
      beforeSegments: segments.filter((s) => s.op !== 'insert'),
      afterSegments: segments.filter((s) => s.op !== 'delete'),
    });
  });
  send.mockResolvedValueOnce({ a2ui: open, text: '' });
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { findAllByRole, findByRole } = renderApp();
  fireEvent.click((await findAllByRole('button', { name: 'Diff' }))[0]);
  const dialog = await findByRole('dialog', { name: 'Diff – Who' });
  // Suggested edits first; one header toggle switches the view (no tabs, no Before/After).
  expect(dialog.querySelector('[role=tab]')).toBeNull();
  const ins = () => dialog.querySelectorAll('.a2-diff--insert');
  const del = () => dialog.querySelectorAll('.a2-diff--delete');
  await waitFor(() => expect(ins()).toHaveLength(1));
  expect(dialog.querySelector('.a2-diff-side')).toBeNull();
  expect(del()[0].textContent).toBe('cash');
  expect(ins()[0].textContent).toBe('[cash](http://x/)'); // plain text: no link formed
  expect(dialog.querySelector('a')).toBeNull();
  fireEvent.click(await findByRole('button', { name: 'Side by side' }));
  await waitFor(() => expect(dialog.querySelector('.a2-diff-side')).not.toBeNull());
  expect(dialog.textContent).not.toMatch(/Before|After/);
  expect(dialog.style.width).toBe('600px');
  expect(dialog.style.height).toBe('80vh');
  expect(dialog.style.maxWidth).toContain('100vw');
  expect(readFileSync('src/catalog/catalog.css', 'utf8')).not.toContain('@container'); // never stacked
  expect(dialog.querySelector('.a2-diff-side')!.querySelectorAll('.a2-diff--insert')).toHaveLength(
    1,
  );
  expect(ins()).toHaveLength(1);
  expect(del()).toHaveLength(1);
  fireEvent.click(await findByRole('button', { name: 'Suggested edits' }));
  await waitFor(() => expect(dialog.querySelector('.a2-diff-side')).toBeNull());
});

it('an Icon with the ai tone is filled with a gradient', async () => {
  send.mockResolvedValueOnce({
    a2ui: [
      surface([
        {
          id: 'root',
          component: 'Icon',
          name: 'star',
          '@metadata': { extensions: { tone: 'ai' } },
        },
      ]),
    ],
    text: '',
  });
  const { findByRole } = renderApp();
  const icon = await findByRole('img', { name: 'AI-generated' });
  const gradient = icon.querySelector('linearGradient')!;
  expect(gradient).not.toBeNull();
  expect(icon.querySelector('g')!.getAttribute('fill')).toBe(`url(#${gradient.id})`);
});

it('builds a catalog with another id and an extra component', async () => {
  const Banner = createComponentImplementation({ ...TextApi, name: 'Banner' }, ({ props }) => (
    <strong data-testid="banner">{props.text}</strong>
  ));
  const id = 'https://example.com/catalogs/workspace.json';
  const processor = new MessageProcessor<ReactCatalogComponent>([buildHeroCatalog(id, [Banner])]);
  processor.processMessages([
    {
      version: '1.0',
      createSurface: {
        surfaceId: 's',
        catalogId: id,
        components: [
          { id: 'root', component: 'Column', children: ['b', 't'] },
          { id: 'b', component: 'Banner', text: 'extra component' },
          { id: 't', component: 'Text', text: 'hero text' },
        ],
      },
    },
  ] as ProcessableMessage[]);
  const { findByTestId, findByText } = render(
    <A2uiSurface surface={processor.model.getSurface('s')!} />,
  );
  expect((await findByTestId('banner')).textContent).toBe('extra component');
  expect(await findByText('hero text')).toBeTruthy();
});

const lastAction = () =>
  (send.mock.lastCall![0].a2ui![0] as { action: { name: string; context: object } }).action;
const textareas = (c: HTMLElement) => c.querySelectorAll('main textarea');

it('sections are one accordion; approved items close and lose all but Regenerate', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockResolvedValueOnce({ a2ui: fixture.approveWho, text: '' });
  const draftWho = fixture.open[0].createSurface.dataModel.sections[0];
  send.mockResolvedValueOnce({
    a2ui: [
      {
        version: '1.0',
        updateDataModel: { surfaceId: 'sar-CASE-001', path: '/sections/0', value: draftWho },
      },
    ],
    text: '',
  });
  const { container, findByRole, findAllByRole } = renderApp();
  await waitFor(() => expect(approveButtons(container)).toHaveLength(7));
  expect(container.querySelectorAll('main .accordion')).toHaveLength(1);
  // The trigger is named by the title only; the heading is HeroUI's, no <h2> inside the button.
  const who = await findByRole('button', { name: 'Who', expanded: true }); // all start open
  expect(who.querySelector('h1, h2, h3, h4')).toBeNull();
  expect(who.closest('[role=heading], h1, h2, h3, h4')).not.toBeNull();
  expect(await findAllByRole('button', { expanded: true })).toHaveLength(7);
  fireEvent.click(approveButtons(container)[0]);
  await waitFor(() => expect(who.getAttribute('aria-expanded')).toBe('false'));
  // Finished: Approve, Approve with changes and Reject are gone, Regenerate stays.
  expect(approveButtons(container)).toHaveLength(6);
  expect(await findAllByRole('button', { name: 'Reject', hidden: true })).toHaveLength(6);
  expect(await findAllByRole('button', { name: 'Regenerate', hidden: true })).toHaveLength(7);
  fireEvent.click(who); // the user can reopen it
  await waitFor(() => expect(who.getAttribute('aria-expanded')).toBe('true'));
  fireEvent.click(who);
  // A regenerate puts it back to draft: the item opens and the full footer returns.
  fireEvent.click((await findAllByRole('button', { name: 'Regenerate', hidden: true }))[0]);
  fireEvent.change((await findByRole('dialog')).querySelector('textarea')!, {
    target: { value: 'again' },
  });
  fireEvent.click(await findByRole('button', { name: 'Regenerate section' }));
  await waitFor(() => expect(approveButtons(container)).toHaveLength(7));
  await waitFor(() => expect(who.getAttribute('aria-expanded')).toBe('true'));
});

it('status and progress render as badges with a capital first letter', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  const { container, findByText } = renderApp();
  const chip = async (text: string | RegExp) => (await findByText(text)).closest('.chip')!;
  expect((await chip('Approved 0/7')).className).toContain('chip--default');
  expect((await chip('1 unsupported claim')).className).toContain('chip--danger');
  await waitFor(() => expect(container.querySelectorAll('.chip--success')).toHaveLength(6));
  // Icons inside the chips: Verified (verified), unsupported (error), Draft (edit).
  const verified = [...container.querySelectorAll('.chip')].find(
    (c) => c.textContent === 'Verified',
  )!;
  expect(verified.querySelector('svg')).not.toBeNull();
  expect((await chip('1 unsupported claim')).querySelector('svg')).not.toBeNull();
  expect(badgeIcon('draft')).toBe('edit');
  expect(badgeIcon('approved')).toBe('check_circle');
  expect(badgeIcon('rejected')).toBe('cancel');
  expect(badgeIcon('Approved 2/7')).toBeUndefined();
  const drafts = [...container.querySelectorAll('.chip')].filter((c) => c.textContent === 'Draft');
  expect(drafts).toHaveLength(7); // stored status stays "draft"
});

it('modal openers are outlined buttons; primary actions keep their style', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  const { container, findAllByRole } = renderApp();
  await waitFor(() => expect(approveButtons(container)).toHaveLength(7));
  for (const name of ['KYC-S001', 'Reject', 'Regenerate'])
    expect((await findAllByRole('button', { name }))[0].className).toContain('button--outline');
  expect(approveButtons(container)[0].className).toContain('button--primary');
});

it('the route opens its case; an unknown case shows an alert', async () => {
  send.mockResolvedValue({ a2ui: [], text: '' });
  renderApp('/sar/CASE-002');
  await waitFor(() => expect(send).toHaveBeenCalledWith({ text: 'open CASE-002' }));
  cleanup();
  send.mockClear();
  const { findByRole } = renderApp('/sar/CASE-999');
  expect((await findByRole('alert')).textContent).toContain('Unknown case CASE-999');
  expect(send).not.toHaveBeenCalled();
});

it('the theme switch cycles System, Light, Dark and remembers the choice', async () => {
  localStorage.removeItem('theme');
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { findByRole } = renderApp();
  const html = document.documentElement;
  fireEvent.click(await findByRole('button', { name: 'Theme: system' }));
  expect(html.classList.contains('dark')).toBe(false);
  expect(localStorage.getItem('theme')).toBe('light');
  fireEvent.click(await findByRole('button', { name: 'Theme: light' }));
  expect(html.classList.contains('dark')).toBe(true);
  expect(localStorage.getItem('theme')).toBe('dark');
  fireEvent.click(await findByRole('button', { name: 'Theme: dark' }));
  expect(html.classList.contains('dark')).toBe(false); // system: jsdom's OS is light
  expect(localStorage.getItem('theme')).toBe('system');
});

it('approve buttons follow inline edits', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { container, findAllByRole } = renderApp();
  await waitFor(() => expect(textareas(container)).toHaveLength(7));
  const withChanges = () => findAllByRole('button', { name: 'Approve with changes' });
  await waitFor(() => expect(approveButtons(container)[0]?.disabled).toBe(false));
  expect((await withChanges())[0]).toHaveProperty('disabled', true);
  const field = textareas(container)[0] as HTMLTextAreaElement;
  fireEvent.change(field, { target: { value: `${field.value} Reviewed.` } });
  await waitFor(() => expect(approveButtons(container)[0].disabled).toBe(true));
  expect((await withChanges())[0]).toHaveProperty('disabled', false);
  fireEvent.click((await withChanges())[0]);
  await waitFor(() => expect(lastAction().name).toBe('approve_with_changes'));
  expect(lastAction().context).toMatchObject({ sectionKey: 'who', text: `${field.value}` });
});

it('reject needs a reason, and notes when the reason is Other', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { findByRole, findAllByRole } = renderApp();
  fireEvent.click((await findAllByRole('button', { name: 'Reject' }))[0]);
  const dialog = await findByRole('dialog', { name: 'Reject Who' });
  const save = await findByRole('button', { name: 'Reject section' });
  expect(save).toHaveProperty('disabled', true); // no reason yet
  const select = dialog.querySelector('select')!; // the Select's native form control
  fireEvent.change(select, { target: { value: 'other' } });
  await waitFor(() => expect(dialog.textContent).toContain('Notes are required for Other.'));
  expect(save).toHaveProperty('disabled', true);
  // Notes are a rich-text editor (jsdom can't type into contenteditable: use its commands).
  const notes = dialog.querySelector('.ProseMirror') as unknown as { editor: Editor };
  notes.editor
    .chain()
    .focus()
    .insertContent('Duplicate of ')
    .toggleBold()
    .insertContent('how')
    .run();
  await waitFor(() => expect(save).toHaveProperty('disabled', false));
  fireEvent.click(save);
  await waitFor(() => expect(lastAction().name).toBe('reject'));
  expect(lastAction().context).toMatchObject({
    reasonCode: 'other',
    notes: 'Duplicate of **how**',
  });
});

it('the case header sticks and condenses once scrolled past', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  const { findByRole, queryByRole, findByText } = renderApp();
  expect(await findByRole('heading', { name: 'Dana Whitfield' })).toBeTruthy();
  expect(await findByRole('button', { name: 'Generate SAR narrative' })).toHaveProperty(
    'disabled',
    true,
  );
  Object.defineProperty(window, 'scrollY', { value: 400, configurable: true });
  fireEvent.scroll(window);
  expect(await findByText(/Dana Whitfield · structuring/)).toBeTruthy();
  expect(queryByRole('heading', { name: 'Dana Whitfield' })).toBeNull();
  Object.defineProperty(window, 'scrollY', { value: 0, configurable: true });
  fireEvent.scroll(window);
  expect(await findByRole('heading', { name: 'Dana Whitfield' })).toBeTruthy();
});

it('badge tones cover screening levels and risk ratings', () => {
  expect(badgeColor('Score 96.0 · hit (score ≥ 90)')).toBe('danger');
  expect(badgeColor('Score 84.0 · possible hit (score 80–89)')).toBe('warning');
  expect(badgeColor('Risk rating: high')).toBe('danger');
  expect(badgeColor('Risk rating: medium')).toBe('warning');
  expect(badgeColor('Risk rating: low')).toBe('success');
  expect(badgeColor('Approved 3/7')).toBe('default');
  expect(badgeColor('draft')).toBe('default');
});

it('badge tones cover screening decisions and dispositions', () => {
  expect(badgeColor('True match')).toBe('danger');
  expect(badgeColor('False match')).toBe('success');
  expect(badgeColor('Needs info')).toBe('warning');
  expect(badgeColor('Escalate to SAR')).toBe('danger');
  expect(badgeColor('Close – no concern')).toBe('success');
  expect(badgeColor('Request more info')).toBe('warning');
});
