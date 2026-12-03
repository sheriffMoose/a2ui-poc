import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import App from './App';
import { sendToAgent } from './a2a';
// Real backend replies, recorded by `uv run python -m app.sar.record_fixture`.
import fixture from './fixtures/case-001.json';

vi.mock('./a2a', () => ({ sendToAgent: vi.fn(), AGENT_URL: 'http://agent.test' }));
const send = vi.mocked(sendToAgent);
afterEach(() => {
  cleanup();
  send.mockReset();
});

it('approve updates progress', async () => {
  send.mockResolvedValueOnce({ a2ui: fixture.open, text: '' });
  send.mockResolvedValueOnce({ a2ui: fixture.approveWho, text: '' });
  const { container, getByText } = render(<App />);
  fireEvent.click(getByText('CASE-001'));
  await waitFor(() => expect(container.textContent).toContain('0 / 7 sections approved'));

  const approve = [...container.querySelectorAll('button')].find(
    (b) => b.textContent?.trim() === 'Approve',
  )!;
  fireEvent.click(approve);
  await waitFor(() =>
    expect(send).toHaveBeenLastCalledWith({
      a2ui: [
        {
          version: '1.0',
          action: expect.objectContaining({
            name: 'approve',
            context: { caseId: 'CASE-001', sectionKey: 'who', draftText: expect.any(String) },
          }),
        },
      ],
    }),
  );
  await waitFor(() => expect(container.textContent).toContain('1 / 7 sections approved'));
});
