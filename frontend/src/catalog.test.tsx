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
    fireEvent.click((await findAllByRole('button', { name: 'Edit' }))[0]);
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
  fireEvent.click(await findByRole('button', { name: 'Save edit' }));
  await waitFor(() =>
    expect(send).toHaveBeenLastCalledWith({
      a2ui: [
        {
          version: '1.0',
          action: expect.objectContaining({
            name: 'edit_save',
            context: expect.objectContaining({ sectionKey: 'who', text: 'saved text' }),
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
