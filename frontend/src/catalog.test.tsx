import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import App from './App';
import { sendToAgent } from './a2a';
import { symbolFor } from './catalog/icons';
import { BASIC_CATALOG_ID, buildHeroCatalog, heroCatalog, heroImplementations } from './catalog';
import fixture from './fixtures/case-001.json';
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
  const { container, getByText, findByRole } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  expect(await findByRole('heading', { name: 'Title' })).toBeTruthy();
  await waitFor(() => expect(approveButtons(container)).toHaveLength(1));
  // HeroUI's Button carries its BEM classes; the stock web component does not.
  expect(approveButtons(container)[0].classList).toContain('button--primary');
  expect(container.querySelector('main .card')).not.toBeNull();
});

it('approve is disabled while a claim is unsupported', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  const { container, getByText } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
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
  const { container, getByText, findByRole } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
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
  const { getByText, findAllByRole, findByRole, queryByRole } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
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

it('progress bar reflects label', async () => {
  send.mockResolvedValueOnce({
    a2ui: [
      surface([
        {
          id: 'root',
          component: 'Text',
          text: '2 / 7 sections approved',
          '@metadata': { extensions: { progressBar: true } },
        },
      ]),
    ],
    text: '',
  });
  const { getByText, findByRole } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  const bar = await findByRole('progressbar');
  expect(bar.getAttribute('aria-valuenow')).toBe('2');
  expect(bar.getAttribute('aria-valuemax')).toBe('7');
  expect(getByText('2 / 7 sections approved')).toBeTruthy();
});

it('narrative card hidden until assembled', async () => {
  const narrative = () => ({
    ...surface([
      { id: 'root', component: 'Column', children: ['label', 'n'] },
      { id: 'label', component: 'Text', text: 'surface ready' },
      {
        id: 'n',
        component: 'Text',
        text: { '@path': '/assembled/markdown' },
        '@metadata': { extensions: { hideWhenEmpty: true, card: true } },
      },
    ]),
  });
  const withModel = (markdown: string) => {
    const m = narrative();
    return { ...m, createSurface: { ...m.createSurface, dataModel: { assembled: { markdown } } } };
  };
  send.mockResolvedValueOnce({ a2ui: [withModel('')], text: '' });
  const first = render(<App />);
  fireEvent.click(first.getByText('CASE-001'));
  await waitFor(() => expect(first.container.textContent).toContain('surface ready'));
  expect(first.container.querySelector('main .card')).toBeNull();
  cleanup();

  send.mockResolvedValueOnce({ a2ui: [withModel('# SAR narrative – CASE-001')], text: '' });
  const second = render(<App />);
  fireEvent.click(second.getByText('CASE-001'));
  await waitFor(() =>
    expect(second.container.querySelector('main .card')?.textContent).toContain('SAR narrative'),
  );
});

it('diff button only on rows with a diff', async () => {
  const open = openFixture((dm) => {
    Object.assign(dm.audit[0], { diff: '-old sentence.\n+new sentence.', hasDiff: true });
  });
  send.mockResolvedValueOnce({ a2ui: open, text: '' });
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { getByText, findAllByRole, findByRole } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  await waitFor(async () =>
    expect(await findAllByRole('button', { name: 'Diff' })).toHaveLength(1),
  );
  fireEvent.click((await findAllByRole('button', { name: 'Diff' }))[0]);
  // The dialog is named by its first heading.
  expect(
    (await findByRole('dialog', { name: 'Diff – who' })).querySelector('pre')?.textContent,
  ).toContain('+new sentence.');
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

it('sections are accordions that close on approve and reopen on click', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockResolvedValueOnce({ a2ui: fixture.approveWho, text: '' });
  const { container, findByRole } = render(<App />);
  fireEvent.click(await findByRole('button', { name: 'CASE-001' }));
  await waitFor(() => expect(textareas(container)).toHaveLength(7)); // every section starts open
  const who = await findByRole('button', { name: /^Who/, expanded: true });
  fireEvent.click(approveButtons(container)[0]);
  await waitFor(() => expect(textareas(container)).toHaveLength(6));
  expect(who.getAttribute('aria-expanded')).toBe('false');
  fireEvent.click(who);
  await waitFor(() => expect(textareas(container)).toHaveLength(7));
});

it('approve buttons follow inline edits', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockResolvedValue({ a2ui: [], text: '' });
  const { container, findByRole, findAllByRole } = render(<App />);
  fireEvent.click(await findByRole('button', { name: 'CASE-001' }));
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
  const { findByRole, findAllByRole } = render(<App />);
  fireEvent.click(await findByRole('button', { name: 'CASE-001' }));
  fireEvent.click((await findAllByRole('button', { name: 'Reject' }))[0]);
  const dialog = await findByRole('dialog', { name: 'Reject Who' });
  const save = await findByRole('button', { name: 'Reject section' });
  expect(save).toHaveProperty('disabled', true); // no reason yet
  const select = dialog.querySelector('select')!; // the Select's native form control
  fireEvent.change(select, { target: { value: 'other' } });
  await waitFor(() => expect(dialog.textContent).toContain('Notes are required for Other.'));
  expect(save).toHaveProperty('disabled', true);
  fireEvent.change(dialog.querySelector('textarea')!, { target: { value: 'Duplicate of how' } });
  await waitFor(() => expect(save).toHaveProperty('disabled', false));
  fireEvent.click(save);
  await waitFor(() => expect(lastAction().name).toBe('reject'));
  expect(lastAction().context).toMatchObject({ reasonCode: 'other', notes: 'Duplicate of how' });
});

it('the case header sticks and condenses once scrolled past', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  const { findByRole, queryByRole, findByText } = render(<App />);
  fireEvent.click(await findByRole('button', { name: 'CASE-001' }));
  expect(await findByRole('heading', { name: 'Dana Whitfield' })).toBeTruthy();
  expect(await findByRole('button', { name: 'Generate SAR narrative' })).toHaveProperty(
    'disabled',
    true,
  );
  Object.defineProperty(window, 'scrollY', { value: 400, configurable: true });
  fireEvent.scroll(window);
  expect(await findByText(/Dana Whitfield · structuring · 0 \/ 7 approved/)).toBeTruthy();
  expect(queryByRole('heading', { name: 'Dana Whitfield' })).toBeNull();
  Object.defineProperty(window, 'scrollY', { value: 0, configurable: true });
  fireEvent.scroll(window);
  expect(await findByRole('heading', { name: 'Dana Whitfield' })).toBeTruthy();
});
