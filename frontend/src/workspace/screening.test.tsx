import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, waitFor } from '@testing-library/react';
import { renderApp } from '../test-utils';
import { streamToOrchestrator, type Reply } from './a2a';
// Real orchestrator replies (open CASE-002, then a True match adjudication), recorded from the aml services.
import fixture from './fixtures/case-002.json';

vi.mock('./a2a', () => ({ ORCHESTRATOR_URL: 'http://orch.test', streamToOrchestrator: vi.fn() }));
const stream = vi.mocked(streamToOrchestrator);
afterEach(() => {
  cleanup();
  stream.mockReset();
});

const replyWith = (a2ui: object[]) => async (_: unknown, onReply: (r: Reply) => void) =>
  onReply({ a2ui, text: '' });

it('adjudication needs a reason and round-trips through the orchestrator', async () => {
  stream.mockImplementationOnce(replyWith(fixture.open));
  stream.mockImplementationOnce(replyWith(fixture.adjudicate));
  const { container, getByText, getByLabelText, queryByLabelText } =
    renderApp('/workspace/CASE-002');
  await waitFor(() => expect(container.textContent).toContain('1 of 1 hits unadjudicated'));
  expect(container.textContent).toContain('Korvane Shipping Ltd');
  const trueMatch = getByText('True match').closest('button')!;
  expect(trueMatch.disabled).toBe(true); // reason required

  fireEvent.input(getByLabelText('Reason (required)'), {
    target: { value: 'Same registry number' },
  });
  await waitFor(() => expect(trueMatch.disabled).toBe(false));
  fireEvent.click(trueMatch);
  await waitFor(() =>
    expect(stream).toHaveBeenLastCalledWith(
      {
        a2ui: [
          {
            version: '1.0',
            action: expect.objectContaining({
              name: 'adjudicate_hit',
              surfaceId: 'screening-CASE-002',
              context: {
                caseId: 'CASE-002',
                hitId: 'CP-201:WL-002',
                decision: 'true_match',
                reason: 'Same registry number',
              },
            }),
          },
        ],
      },
      expect.any(Function),
    ),
  );
  await waitFor(() => expect(container.textContent).toContain('0 of 1 hits unadjudicated'));
  // Adjudicated: no more buttons or reason field, the decision is a badge with its reason.
  expect(trueMatch.isConnected).toBe(false);
  expect(queryByLabelText('Reason (required)')).toBeNull();
  const badge = getByText('True match');
  expect(badge.closest('button')).toBeNull();
  expect(badge.closest('.chip')).not.toBeNull();
  expect(container.textContent).toContain('Same registry number (');
});

it('links the audit export for the open case', async () => {
  stream.mockImplementationOnce(replyWith(fixture.open));
  const { getByText } = renderApp('/workspace/CASE-002');
  const link = getByText('Export audit trail').closest('a')!;
  expect(link.getAttribute('href')).toBe('http://orch.test/audit/CASE-002');
});
