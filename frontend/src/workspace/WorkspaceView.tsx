import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { useLocation } from 'react-router';
import { Alert, Card, Skeleton } from '@heroui/react';
import { A2uiSurface, type ReactCatalogComponent } from '@a2ui/react';
import { MessageProcessor, type ProcessableMessage } from '@a2ui/web_core';
import { heroCatalog } from '../catalog';
import { ORCHESTRATOR_URL, streamToOrchestrator, type Reply } from './a2a';
import { onceReporter } from '../onceReporter';
import { amlCatalog } from './aml-catalog';

// One panel per surface-ID prefix (the summary, the orchestrator's SPECIALISTS, the network, the
// disposition); a skeleton
// holds its place until its createSurface, or the orchestrator's error card for it, arrives.
export const PANELS = [
  'orchestrator-summary',
  'screening',
  'kyc',
  'adverse_media',
  'orchestrator-network',
  'orchestrator-disposition',
];

// Full-width panels; the others pair up (screening + KYC, adverse media + network).
const WIDE = new Set(['orchestrator-summary', 'orchestrator-disposition']);

/** The case's panels; App's router supplies `caseId` (a tab click or a reload reopens it). */
export default function WorkspaceView({ caseId }: { caseId: string }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>();
  const [agentText, setAgentText] = useState<string>();

  const [ws] = useState(() => {
    const listeners = new Set<() => void>();
    let version = 0;
    const changed = () => {
      version++;
      listeners.forEach((l) => l());
    };
    const send = (payload: { text?: string; a2ui?: object[] }) =>
      streamToOrchestrator(payload, apply);
    const p = new MessageProcessor<ReactCatalogComponent>(
      // HeroUI renders the basic components (same catalog id); AML adds CounterpartyNetwork.
      [heroCatalog, amlCatalog],
      async (action) => {
        try {
          await send({ a2ui: [{ version: '1.0', action }] });
        } catch (e) {
          setError(String(e)); // e.g. orchestrator down: the click must not fail silently
        }
      },
      { version: '1.0' },
    );
    p.model.onError.subscribe(
      onceReporter((error) => {
        console.error('A2UI renderer error', error);
        send({ a2ui: [{ version: '1.0', error }] }).catch((e) =>
          console.error('Could not report the renderer error', e),
        );
      }),
    );
    function apply({ a2ui, text }: Reply) {
      if (text) setAgentText(text);
      // A repeated createSurface for an existing id is an error: keep the live surface.
      const fresh = a2ui.filter((m) => {
        const id = (m as { createSurface?: { surfaceId: string } }).createSurface?.surfaceId;
        return !(id && p.model.getSurface(id));
      });
      const deletes: object[] = fresh.filter((m) => 'deleteSurface' in m);
      p.processMessages(fresh.filter((m) => !deletes.includes(m)) as ProcessableMessage[]);
      changed();
      // Delete once React has swapped the slot to the new panel: disposing a surface that is
      // still mounted makes its Lit elements update without a controller.
      if (deletes.length)
        setTimeout(() => {
          p.processMessages(deletes as ProcessableMessage[]);
          changed();
        });
    }
    const subscribe = (l: () => void) => (listeners.add(l), () => listeners.delete(l));
    return { p, send, subscribe, version: () => version };
  });
  useSyncExternalStore(ws.subscribe, ws.version);

  const open = async (id: string) => {
    setError(undefined);
    setAgentText(undefined);
    setLoading(true);
    try {
      await ws.send({ text: `open ${id}` });
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  // Once per navigation, as in App: StrictMode's second effect run must not send a second `open`.
  const location = useLocation();
  const opened = useRef('');
  useEffect(() => {
    const key = `${caseId}@${location.key}`;
    if (opened.current === key) return;
    opened.current = key;
    open(caseId);
  }, [caseId, location.key]); // eslint-disable-line react-hooks/exhaustive-deps

  const surfaces = [...ws.p.model.surfacesMap.values()].filter((s) => s.id.endsWith(`-${caseId}`));
  const expected = PANELS.map((prefix) => `${prefix}-${caseId}`);
  const errorCard = (prefix: string) => `orchestrator-error-${prefix}-${caseId}`;
  const placed = [...expected, ...PANELS.map(errorCard)];
  const others = surfaces.filter((s) => !placed.includes(s.id));
  return (
    <section className="flex flex-col gap-4">
      <div className="flex justify-end">
        <a
          href={`${ORCHESTRATOR_URL}/audit/${caseId}`}
          download={`audit-${caseId}.json`}
          className="button button--sm button--secondary"
        >
          Export audit trail
        </a>
      </div>
      {agentText && (
        <Alert>
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>{agentText}</Alert.Description>
          </Alert.Content>
        </Alert>
      )}
      {error && (
        <Alert status="danger" role="alert">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>{error}</Alert.Description>
          </Alert.Content>
        </Alert>
      )}
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
        {PANELS.map((prefix) => {
          const id = `${prefix}-${caseId}`;
          const surface = ws.p.model.getSurface(id) ?? ws.p.model.getSurface(errorCard(prefix));
          const span = WIDE.has(prefix) ? 'lg:col-span-2' : '';
          if (surface)
            return (
              <div key={surface.id} className={span}>
                <A2uiSurface surface={surface} />
              </div>
            );
          return loading ? (
            <Card key={id} aria-busy="true" aria-label={`Loading ${id}`} className={span}>
              <Card.Content className="gap-3">
                <Skeleton className="h-5 w-1/3 rounded-lg" />
                <Skeleton className="h-3 w-2/3 rounded-lg" />
                <Skeleton className="h-3 w-full rounded-lg" />
                <Skeleton className="h-3 w-5/6 rounded-lg" />
              </Card.Content>
            </Card>
          ) : null;
        })}
        {others.map((s) => (
          <div key={s.id} className="lg:col-span-2">
            <A2uiSurface surface={s} />
          </div>
        ))}
      </div>
    </section>
  );
}
