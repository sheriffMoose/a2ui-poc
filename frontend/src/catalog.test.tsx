import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import App from './App';
import { sendToAgent } from './a2a';
import { symbolFor } from './catalog/icons';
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
