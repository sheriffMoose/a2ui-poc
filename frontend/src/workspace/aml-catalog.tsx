import { useEffect, useRef, useSyncExternalStore } from 'react';
import { Button } from '@heroui/react';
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

// Cytoscape draws on a canvas, so it needs literal colours: one palette per theme.
const PALETTES = {
  light: {
    risk: { hit: '#d32f2f', high: '#e64a19', medium: '#f9a825', low: '#43a047' },
    other: '#757575',
    label: '#27272a',
    labelBg: '#ffffff',
    edge: '#a1a1aa',
  },
  dark: {
    risk: { hit: '#f87171', high: '#fb923c', medium: '#facc15', low: '#4ade80' },
    other: '#a1a1aa',
    label: '#e4e4e7',
    labelBg: '#18181b',
    edge: '#52525b',
  },
} as const;
type Palette = (typeof PALETTES)[keyof typeof PALETTES];
const riskColour = (p: Palette, level: string) =>
  (p.risk as Record<string, string>)[level] ?? p.other;

// The theme is the `dark` class on <html> (theme.ts); follow it live.
const subscribeTheme = (onChange: () => void) => {
  const mo = new MutationObserver(onChange);
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
  return () => mo.disconnect();
};
const isDark = () => document.documentElement.classList.contains('dark');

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
    const graph = JSON.stringify([nodes, edges]); // rebuild only when the data or theme changes
    const palette = PALETTES[useSyncExternalStore(subscribeTheme, isDark) ? 'dark' : 'light'];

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
              'background-color': (n) => riskColour(palette, n.data('riskLevel')),
              color: palette.label,
              // A backdrop so a label stays legible where an edge runs under it.
              'text-background-color': palette.labelBg,
              'text-background-opacity': 0.85,
              'text-background-padding': '1px',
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
            style: { width: 'data(width)', 'line-color': palette.edge, 'curve-style': 'straight' },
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
    }, [graph, palette]);

    return (
      <div>
        <div
          ref={container}
          role="img"
          aria-label={`Counterparty network: ${nodes.length} nodes, ${edges.length} edges`}
          className="h-[280px] rounded-lg border border-separator"
        />
        {/* Keyboard and screen-reader access to the same click as the canvas. */}
        <ul className="mt-2 flex flex-wrap gap-1">
          {nodes.map((n) => (
            <li key={n.id}>
              <Button size="sm" variant="outline" onPress={() => clickNode(context, n.id)}>
                <span aria-hidden style={{ color: riskColour(palette, n.riskLevel) }}>
                  ●
                </span>
                {n.label} ({n.riskLevel})
              </Button>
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
