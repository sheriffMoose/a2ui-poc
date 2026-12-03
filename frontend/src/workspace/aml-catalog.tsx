import { useEffect, useRef } from 'react';
import cytoscape from 'cytoscape';
import { z } from 'zod';
import { createComponentImplementation, type ReactCatalogComponent } from '@a2ui/react';
import { Catalog, type ComponentContext } from '@a2ui/web_core';
import { ActionSchema, DynamicValueSchema } from '@a2ui/web_core/v1_0';

// Same id as backend/app/aml/catalog/aml_catalog.json (catalogId and $id).
export const AML_CATALOG_ID = 'https://a2ui-poc.local/catalogs/aml/v1/catalog.json';

// Kept in sync with the catalog JSON by hand (no TS codegen); aml-catalog.test.tsx checks the names.
export const CounterpartyNetworkSchema = z.object({
  nodes: DynamicValueSchema,
  edges: DynamicValueSchema,
  onNodeClick: ActionSchema.optional(),
});

type Node = { id: string; label: string; type: string; riskLevel: string };
type Edge = { source: string; target: string; totalAmount: number; txnCount: number };

const COLOURS: Record<string, string> = {
  hit: '#d32f2f',
  high: '#e64a19',
  medium: '#f9a825',
  low: '#43a047',
};

/** Dispatches onNodeClick with the clicked node's id merged into the resolved event context. */
async function clickNode(context: ComponentContext, nodeId: string) {
  const raw = context.componentModel.properties.onNodeClick;
  if (!raw) return;
  const resolved = (await context.dataContext.resolveAction(raw)) as
    { event?: { context?: Record<string, unknown> } } | undefined;
  if (!resolved?.event) return; // invalid or failed: already reported by the resolver
  await context.dispatchAction({
    ...resolved,
    event: { ...resolved.event, context: { ...resolved.event.context, nodeId } },
  });
}

const CounterpartyNetwork = createComponentImplementation(
  { name: 'CounterpartyNetwork', schema: CounterpartyNetworkSchema },
  ({ props, context }) => {
    const nodes = (Array.isArray(props.nodes) ? props.nodes : []) as Node[];
    const edges = (Array.isArray(props.edges) ? props.edges : []) as Edge[];
    const container = useRef<HTMLDivElement>(null);
    const contextRef = useRef(context);
    contextRef.current = context;
    const graph = JSON.stringify([nodes, edges]); // rebuild only when the data changes

    useEffect(() => {
      const [nodes, edges] = JSON.parse(graph) as [Node[], Edge[]];
      const max = Math.max(1, ...edges.map((e) => e.totalAmount));
      const cy = cytoscape({
        container: container.current,
        elements: [
          ...nodes.map((n) => ({ data: { ...n } })),
          ...edges.map((e) => ({
            data: { ...e, id: `${e.source}->${e.target}`, width: 1 + (9 * e.totalAmount) / max },
          })),
        ],
        style: [
          {
            selector: 'node',
            style: {
              label: 'data(label)',
              'background-color': (n) => COLOURS[n.data('riskLevel')] ?? '#757575',
              'font-size': 10,
              'text-wrap': 'wrap',
              'text-max-width': '90px',
            },
          },
          {
            selector: 'node[type = "subject"]',
            style: { shape: 'diamond', width: 40, height: 40 },
          },
          {
            selector: 'edge',
            style: { width: 'data(width)', 'line-color': '#9e9e9e', 'curve-style': 'straight' },
          },
        ],
        // Subject at the center, counterparties on the ring around it.
        layout: {
          name: 'concentric',
          concentric: (n) => (n.data('type') === 'subject' ? 2 : 1),
          levelWidth: () => 1,
          minNodeSpacing: 40,
        },
        userZoomingEnabled: false,
      });
      cy.on('tap', 'node', (e) => clickNode(contextRef.current, e.target.id()));
      // Cytoscape caches the container's page position; panels streaming in above move it.
      const refresh = () => cy.resize();
      const el = container.current!;
      el.addEventListener('pointerdown', refresh, true);
      return () => {
        el.removeEventListener('pointerdown', refresh, true);
        cy.destroy();
      };
    }, [graph]);

    return (
      <div>
        <div
          ref={container}
          role="img"
          aria-label={`Counterparty network: ${nodes.length} nodes, ${edges.length} edges`}
          style={{ height: 280, border: '1px solid #e0e0e0', borderRadius: 8 }}
        />
        {/* Keyboard and screen-reader access to the same click as the canvas. */}
        <ul style={{ listStyle: 'none', padding: 0, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          {nodes.map((n) => (
            <li key={n.id}>
              <button onClick={() => clickNode(context, n.id)}>
                <span style={{ color: COLOURS[n.riskLevel] }}>●</span> {n.label} ({n.riskLevel})
              </button>
            </li>
          ))}
        </ul>
      </div>
    );
  },
);

export const amlCatalog = new Catalog<ReactCatalogComponent>(AML_CATALOG_ID, '1.0', [
  CounterpartyNetwork,
]);
