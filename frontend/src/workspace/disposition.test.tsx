import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, waitFor } from '@testing-library/react';
import type { Editor } from '@tiptap/react';
import { renderApp } from '../test-utils';
import { streamToOrchestrator, type Reply } from './a2a';
// Real orchestrator replies (open CASE-002, a True match adjudication, then Escalate to SAR).
import fixture from './fixtures/case-002.json';

vi.mock('./a2a', () => ({ ORCHESTRATOR_URL: 'http://orch.test', streamToOrchestrator: vi.fn() }));
const stream = vi.mocked(streamToOrchestrator);
afterEach(() => {
  cleanup();
  stream.mockReset();
});

const replyWith = (a2ui: object[]) => async (_: unknown, onReply: (r: Reply) => void) =>
  onReply({ a2ui, text: '' });

it('disposition is gated on screening, then shows the decision read-only', async () => {
  stream.mockImplementationOnce(replyWith(fixture.open));
  stream.mockImplementationOnce(replyWith(fixture.adjudicate));
  stream.mockImplementationOnce(replyWith(fixture.dispose));
  const { container, getByText, getByRole, queryByRole } = renderApp('/workspace/CASE-002');
  await waitFor(() => expect(container.textContent).toContain('Disposition'));
  // Re-queried: the tooltip wrapper comes and goes with the failed checks.
  const button = (name: string) => getByRole('button', { name }) as HTMLButtonElement;
  expect(container.textContent).toContain('Screening: 1 unadjudicated, 0 needs info.');

  // The reason is a rich-text editor (jsdom can't type into contenteditable: use its commands).
  const reason = container.querySelector('.ProseMirror') as unknown as { editor: Editor };
  await waitFor(() => expect(reason.editor).toBeTruthy());
  reason.editor.commands.insertContent('Sanctioned owner');
  // Still blocked by the gate: disabled, with the reason as a tooltip.
  await waitFor(() =>
    expect(button('Escalate to SAR').closest('[title]')?.getAttribute('title')).toContain(
      'Needs every screening hit adjudicated',
    ),
  );
  expect(button('Escalate to SAR').disabled).toBe(true);
  expect(button('Request more info').disabled).toBe(true);

  // Adjudicating the hit (routed to screening) brings the refreshed gate along.
  fireEvent.input(getByRole('textbox', { name: 'Reason (required)' }), {
    target: { value: 'Same registry number' },
  });
  fireEvent.click(getByText('True match').closest('button')!);
  await waitFor(() => expect(button('Escalate to SAR').disabled).toBe(false));
  expect(container.textContent).toContain('Screening: 0 unadjudicated, 0 needs info.');

  fireEvent.click(button('Escalate to SAR'));
  await waitFor(() =>
    expect(stream).toHaveBeenLastCalledWith(
      {
        a2ui: [
          {
            version: '1.0',
            action: expect.objectContaining({
              name: 'disposition',
              surfaceId: 'orchestrator-disposition-CASE-002',
              context: {
                caseId: 'CASE-002',
                decision: 'escalate_to_sar',
                reason: 'Sanctioned owner',
              },
            }),
          },
        ],
      },
      expect.any(Function),
    ),
  );
  // Read-only: the buttons are gone, the decision is a badge with its reason.
  await waitFor(() => expect(queryByRole('button', { name: 'Escalate to SAR' })).toBeNull());
  expect(getByText('Escalate to SAR')).toBeTruthy();
  expect(container.textContent).toContain('2 relevant articles');
});
