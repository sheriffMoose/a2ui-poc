/// <reference types="node" />
import { readFileSync } from 'node:fs';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import cytoscape from 'cytoscape';
import WorkspaceView, { PANELS } from './WorkspaceView';
import { streamToOrchestrator, type Reply } from './a2a';
import { AML_CATALOG_ID, CounterpartyNetworkSchema } from './aml-catalog';
// Real orchestrator replies: the network surface of open CASE-002, then a click on CP-201.
import fixture from './fixtures/case-002-network.json';

vi.mock('./a2a', () => ({ ORCHESTRATOR_URL: 'http://orch.test', streamToOrchestrator: vi.fn() }));
// jsdom has no canvas: record what the component hands Cytoscape instead of drawing it.
vi.mock('cytoscape', () => ({
  default: vi.fn(() => ({ on: vi.fn(), destroy: vi.fn() })),
}));
const stream = vi.mocked(streamToOrchestrator);
const cy = vi.mocked(cytoscape);
afterEach(() => {
  cleanup();
  stream.mockReset();
  cy.mockClear();
});

const replyWith = (a2ui: object[]) => async (_: unknown, onReply: (r: Reply) => void) =>
  onReply({ a2ui, text: '' });

it('zod prop names match the catalog JSON property names', () => {
  // vitest runs from frontend/
  const catalog = JSON.parse(readFileSync('../backend/app/aml/catalog/aml_catalog.json', 'utf-8'));
  expect(catalog.catalogId).toBe(AML_CATALOG_ID);
  const json = Object.keys(catalog.components.CounterpartyNetwork.properties).filter(
    (k) => k !== 'component',
  );
  expect(Object.keys(CounterpartyNetworkSchema.shape).sort()).toEqual(json.sort());
});

it('has a skeleton slot for the network panel', () => {
  expect(PANELS).toContain('orchestrator-network');
});

it('renders the network from the data model and drills down on a node click', async () => {
  stream.mockImplementationOnce(replyWith(fixture.open));
  stream.mockImplementationOnce(replyWith(fixture.click));
  const { container, getByRole, getByText } = render(<WorkspaceView />);
  fireEvent.click(getByText('CASE-002'));

  await waitFor(() =>
    expect(getByRole('img').getAttribute('aria-label')).toBe(
      'Counterparty network: 4 nodes, 3 edges',
    ),
  );
  const { elements } = cy.mock.lastCall![0] as unknown as {
    elements: { data: Record<string, unknown> }[];
  };
  const nodes = elements.filter((e) => !('source' in e.data));
  expect(nodes).toHaveLength(4);
  expect(nodes.find((n) => n.data.id === 'CP-201')!.data.riskLevel).toBe('hit');

  fireEvent.click(getByText(/Corvane Shipping Ltd/).closest('button')!);
  await waitFor(() =>
    expect(stream).toHaveBeenLastCalledWith(
      {
        a2ui: [
          {
            version: '1.0',
            action: expect.objectContaining({
              name: 'open_counterparty',
              surfaceId: 'orchestrator-network-CASE-002',
              context: { caseId: 'CASE-002', nodeId: 'CP-201' },
            }),
          },
        ],
      },
      expect.any(Function),
    ),
  );
  await waitFor(() =>
    expect(container.textContent).toContain('Transactions with Corvane Shipping Ltd'),
  );
  expect(container.textContent).toContain('USD');
});
