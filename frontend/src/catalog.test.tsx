import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import App from './App';
import { sendToAgent } from './a2a';
import { symbolFor } from './catalog/icons';
import { BASIC_CATALOG_ID, buildHeroCatalog, heroCatalog, heroImplementations } from './catalog';
import fixture from './fixtures/case-001.json';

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
