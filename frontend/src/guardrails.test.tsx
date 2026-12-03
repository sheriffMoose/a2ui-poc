import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import App from './App';
import { sendToAgent } from './a2a';
import fixture from './fixtures/case-001.json';

vi.mock('./a2a', () => ({ sendToAgent: vi.fn(), AGENT_URL: 'http://agent.test' }));
const send = vi.mocked(sendToAgent);
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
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

it('rejects unknown component type', async () => {
  const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
  send.mockResolvedValue({ a2ui: [], text: '' });
  send.mockResolvedValueOnce({
    a2ui: [
      surface([
        { id: 'root', component: 'Column', children: ['ok', 'x'] },
        { id: 'ok', component: 'Text', text: 'catalog text' },
        { id: 'x', component: 'ScriptTag', text: 'alert(1)' },
      ]),
    ],
    text: '',
  });
  const { container, getByText } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  await waitFor(() => expect(container.textContent).toContain('catalog text'));
  expect(container.textContent).not.toContain('alert(1)');
  expect(container.innerHTML.toLowerCase()).not.toContain('scripttag');
  // The renderer error goes to the browser console and to the agent as an A2UI error message.
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith({
      a2ui: [
        {
          version: '1.0',
          error: expect.objectContaining({
            code: 'UNKNOWN_COMPONENT_TYPE',
            surfaceId: 'sar-CASE-001',
          }),
        },
      ],
    }),
  );
  expect(consoleError).toHaveBeenCalledWith(
    'A2UI renderer error',
    expect.objectContaining({ code: 'UNKNOWN_COMPONENT_TYPE' }),
  );
});

it('reopening a case does not recreate the surface', async () => {
  const consoleError = vi.spyOn(console, 'error');
  send.mockResolvedValue({ a2ui: fixture.open, text: '' });
  const { container, getByText } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  await waitFor(() => expect(container.textContent).toContain('0 / 7 sections approved'));
  fireEvent.click(getByText('CASE-001'));
  await waitFor(() => expect(send).toHaveBeenCalledTimes(2));
  await new Promise((r) => setTimeout(r, 50));
  expect(container.textContent).toContain('0 / 7 sections approved');
  expect(consoleError).not.toHaveBeenCalled();
  expect(send).not.toHaveBeenCalledWith({
    a2ui: [expect.objectContaining({ error: expect.anything() })],
  });
});

it('renders no images or links from Markdown text', async () => {
  send.mockResolvedValueOnce({
    a2ui: [
      surface([
        {
          id: 'root',
          component: 'Text',
          text: 'hello ![x](http://x/a.png) and [y](http://y/) end',
        },
      ]),
    ],
    text: '',
  });
  const { container, getByText } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  await waitFor(() => expect(container.textContent).toContain('hello'));
  await waitFor(() => expect(container.textContent).toContain('y'));
  expect(container.querySelector('main img')).toBeNull();
  expect(container.querySelector('main a[href="http://y/"]')).toBeNull();
});

it('shows an error when an action cannot reach the agent', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockRejectedValueOnce(new Error('backend down'));
  const { container, getByText } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  await waitFor(() => expect(container.textContent).toContain('0 / 7 sections approved'));
  fireEvent.click(
    [...container.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Approve')!,
  );
  await waitFor(() =>
    expect(container.querySelector('[role=alert]')?.textContent).toContain('backend down'),
  );
});

it('renders no images or links from Markdown inside a modal (portal)', async () => {
  send.mockResolvedValueOnce({
    a2ui: [
      surface([
        { id: 'root', component: 'Modal', trigger: 'open', content: 'body' },
        { id: 'open', component: 'Text', text: 'Open' },
        { id: 'body', component: 'Text', text: 'in modal ![x](http://x/a.png) [y](http://y/) end' },
      ]),
    ],
    text: '',
  });
  const { getByText, findByRole } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  fireEvent.click(await findByRole('button', { name: 'Open' }));
  const dialog = await findByRole('dialog');
  await waitFor(() => expect(dialog.textContent).toContain('in modal'));
  await waitFor(() => expect(dialog.textContent).toContain('y end'));
  expect(document.querySelector('img')).toBeNull();
  expect(document.querySelector('a[href]')).toBeNull();
});
