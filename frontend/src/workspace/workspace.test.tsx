import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, waitFor } from '@testing-library/react';
import { PANELS } from './WorkspaceView';
import { renderApp } from '../test-utils';
import { streamToOrchestrator, type Reply } from './a2a';
// Real orchestrator replies (open CASE-003, then Flag), recorded from the aml services.
import fixture from './fixtures/case-003.json';
// open CASE-003 with adverse_media down (error card), then Retry once it is back.
import down from './fixtures/case-003-media-down.json';

vi.mock('./a2a', () => ({ ORCHESTRATOR_URL: 'http://orch.test', streamToOrchestrator: vi.fn() }));
const stream = vi.mocked(streamToOrchestrator);
afterEach(() => {
  cleanup();
  stream.mockReset();
});

const replyWith = (a2ui: object[]) => async (_: unknown, onReply: (r: Reply) => void) =>
  onReply({ a2ui, text: '' });

it('shows a skeleton per panel, then the summary and KYC panels', async () => {
  let finish!: () => void;
  stream.mockImplementationOnce(async (_, onReply) => {
    await new Promise<void>((r) => (finish = r));
    onReply({ a2ui: fixture.open, text: '' });
  });
  const { container, getAllByLabelText } = renderApp('/workspace/CASE-003');
  await waitFor(() => expect(getAllByLabelText(/^Loading /)).toHaveLength(PANELS.length));
  finish();
  await waitFor(() => expect(container.textContent).toContain('KYC profile'));
  expect(container.textContent).toContain('Freelancer account, turnover above profile');
  expect(container.textContent).toContain('Freelance graphic designer');
  expect(container.querySelectorAll('[aria-busy]')).toHaveLength(0);
});

it('flag button round-trips through the orchestrator', async () => {
  stream.mockImplementationOnce(replyWith(fixture.open));
  stream.mockImplementationOnce(replyWith(fixture.flag));
  const { container, getByText } = renderApp('/workspace/CASE-003');
  await waitFor(() => expect(container.textContent).toContain('No KYC refresh flag'));
  fireEvent.click(getByText('Flag KYC refresh needed'));
  await waitFor(() =>
    expect(stream).toHaveBeenLastCalledWith(
      {
        a2ui: [
          {
            version: '1.0',
            action: expect.objectContaining({
              name: 'flag_kyc_refresh',
              surfaceId: 'kyc-CASE-003',
              context: { caseId: 'CASE-003' },
            }),
          },
        ],
      },
      expect.any(Function),
    ),
  );
  await waitFor(() => expect(container.textContent).toContain('KYC refresh flagged'));
});

it('expects a panel from every specialist, screening included', () => {
  expect(PANELS).toEqual([
    'orchestrator-summary',
    'screening',
    'kyc',
    'adverse_media',
    'orchestrator-network',
    'orchestrator-disposition',
  ]);
});

it('rejects an unknown component in a workspace surface and reports it', async () => {
  const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
  stream.mockImplementation(async () => {});
  stream.mockImplementationOnce(
    replyWith([
      {
        version: '1.0',
        createSurface: {
          surfaceId: 'kyc-CASE-003',
          catalogId: 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json',
          components: [
            { id: 'root', component: 'Column', children: ['ok', 'x'] },
            { id: 'ok', component: 'Text', text: 'catalog text' },
            { id: 'x', component: 'Marquee', text: 'rogue text' },
          ],
        },
      },
    ]),
  );
  const { container } = renderApp('/workspace/CASE-003');
  await waitFor(() => expect(container.textContent).toContain('catalog text'));
  expect(container.textContent).not.toContain('rogue text');
  expect(container.innerHTML.toLowerCase()).not.toContain('marquee');
  // Reported to the orchestrator as an A2UI error (and to the console).
  await waitFor(() =>
    expect(stream).toHaveBeenCalledWith(
      {
        a2ui: [
          {
            version: '1.0',
            error: expect.objectContaining({
              code: 'UNKNOWN_COMPONENT_TYPE',
              surfaceId: 'kyc-CASE-003',
            }),
          },
        ],
      },
      expect.any(Function),
    ),
  );
  expect(consoleError).toHaveBeenCalledWith(
    'A2UI renderer error',
    expect.objectContaining({ code: 'UNKNOWN_COMPONENT_TYPE' }),
  );
  consoleError.mockRestore();
});

it('streams panels in as they arrive and puts an error card in the failed slot', async () => {
  const byId = (id: string) =>
    down.open.filter((m) => m.createSurface?.surfaceId === `${id}-CASE-003`);
  const [summary, kyc, error] = [
    'orchestrator-summary',
    'kyc',
    'orchestrator-error-adverse_media',
  ].map(byId);
  let next!: () => void;
  const step = () => new Promise<void>((r) => (next = r));
  stream.mockImplementationOnce(async (_, onReply) => {
    onReply({ a2ui: summary, text: '' });
    await step();
    onReply({ a2ui: kyc, text: '' });
    await step();
    onReply({ a2ui: error, text: '' });
  });
  const { container, getAllByLabelText, queryByLabelText } = renderApp('/workspace/CASE-003');
  await waitFor(() => expect(container.textContent).toContain('Freelancer account'));
  expect(getAllByLabelText(/^Loading /)).toHaveLength(PANELS.length - 1);
  next();
  await waitFor(() => expect(container.textContent).toContain('KYC profile'));
  expect(queryByLabelText('Loading adverse_media-CASE-003')).not.toBeNull();
  next();
  await waitFor(() => expect(container.textContent).toContain('Adverse media unavailable'));
  expect(container.querySelectorAll('[aria-busy]')).toHaveLength(0);
  // The error card sits in adverse_media's slot, after KYC.
  const text = container.textContent ?? '';
  expect(text.indexOf('KYC profile')).toBeLessThan(text.indexOf('Adverse media unavailable'));
});

it('Retry re-calls the agent, deletes the error card and shows the panel', async () => {
  stream.mockImplementationOnce(replyWith(down.open));
  stream.mockImplementationOnce(replyWith(down.retry));
  const { container, getByText } = renderApp('/workspace/CASE-003');
  await waitFor(() => expect(container.textContent).toContain('Adverse media unavailable'));
  fireEvent.click(getByText('Retry'));
  await waitFor(() =>
    expect(stream).toHaveBeenLastCalledWith(
      {
        a2ui: [
          {
            version: '1.0',
            action: expect.objectContaining({
              name: 'retry_agent',
              surfaceId: 'orchestrator-error-adverse_media-CASE-003',
              context: { caseId: 'CASE-003', agent: 'adverse_media' },
            }),
          },
        ],
      },
      expect.any(Function),
    ),
  );
  await waitFor(() => expect(container.textContent).toContain('Sable Ridge trail reopens'));
  expect(container.textContent).not.toContain('Adverse media unavailable');
});

it('/workspace opens CASE-002; tabs keep the view and the view switch keeps the case', async () => {
  stream.mockImplementation(async () => {});
  const { getByRole } = renderApp('/workspace');
  await waitFor(() =>
    expect(stream).toHaveBeenCalledWith({ text: 'open CASE-002' }, expect.any(Function)),
  );
  expect(getByRole('link', { name: 'CASE-002' }).getAttribute('aria-current')).toBe('page');
  expect(getByRole('link', { name: 'CASE-003' }).getAttribute('href')).toBe('/workspace/CASE-003');
  expect(getByRole('link', { name: 'SAR review' }).getAttribute('href')).toBe('/sar/CASE-002');
  expect(getByRole('link', { name: 'Workspace' }).getAttribute('aria-current')).toBe('page');
});
