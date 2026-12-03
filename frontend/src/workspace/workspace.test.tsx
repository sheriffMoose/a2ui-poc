import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import WorkspaceView, { PANELS } from './WorkspaceView';
import { streamToOrchestrator, type Reply } from './a2a';
// Real orchestrator replies (open CASE-003, then Flag), recorded from the aml services.
import fixture from './fixtures/case-003.json';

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
  const { container, getByText, getAllByLabelText } = render(<WorkspaceView />);
  fireEvent.click(getByText('CASE-003'));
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
  const { container, getByText } = render(<WorkspaceView />);
  fireEvent.click(getByText('CASE-003'));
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
