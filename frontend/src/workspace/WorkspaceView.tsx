import { useState, useSyncExternalStore } from 'react';
import { A2uiSurface, type ReactCatalogComponent } from '@a2ui/react';
import { MessageProcessor, type ProcessableMessage } from '@a2ui/web_core';
import { basicCatalog } from '@a2ui/web_core/catalogs/basic/v1';
import { ORCHESTRATOR_URL, streamToOrchestrator, type Reply } from './a2a';

const CASES = ['CASE-001', 'CASE-002', 'CASE-003'];
// One panel per surface-ID prefix; a skeleton holds its place until its createSurface arrives.
export const PANELS = ['orchestrator-summary', 'kyc', 'screening'];

export default function WorkspaceView() {
  const [caseId, setCaseId] = useState<string>();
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
      // TODO(heroui): use heroCatalog
      [basicCatalog],
      async (action) => {
        try {
          await send({ a2ui: [{ version: '1.0', action }] });
        } catch (e) {
          setError(String(e)); // e.g. orchestrator down: the click must not fail silently
        }
      },
      { version: '1.0' },
    );
    p.model.onError.subscribe((error) => {
      console.error('A2UI renderer error', error);
      send({ a2ui: [{ version: '1.0', error }] }).catch((e) =>
        console.error('Could not report the renderer error', e),
      );
    });
    function apply({ a2ui, text }: Reply) {
      if (text) setAgentText(text);
      // A repeated createSurface for an existing id is an error: keep the live surface.
      const fresh = a2ui.filter((m) => {
        const id = (m as { createSurface?: { surfaceId: string } }).createSurface?.surfaceId;
        return !(id && p.model.getSurface(id));
      });
      p.processMessages(fresh as ProcessableMessage[]);
      changed();
    }
    const subscribe = (l: () => void) => (listeners.add(l), () => listeners.delete(l));
    return { p, send, subscribe, version: () => version };
  });
  useSyncExternalStore(ws.subscribe, ws.version);

  const open = async (id: string) => {
    setCaseId(id);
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

  const surfaces = caseId
    ? [...ws.p.model.surfacesMap.values()].filter((s) => s.id.endsWith(`-${caseId}`))
    : [];
  const expected = PANELS.map((prefix) => `${prefix}-${caseId}`);
  const others = surfaces.filter((s) => !expected.includes(s.id));
  return (
    <section>
      <nav style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {CASES.map((id) => (
          <button key={id} onClick={() => open(id)} aria-pressed={caseId === id}>
            {id}
          </button>
        ))}
      </nav>
      {caseId && (
        <p>
          <a href={`${ORCHESTRATOR_URL}/audit/${caseId}`} download={`audit-${caseId}.json`}>
            Export audit trail
          </a>
        </p>
      )}
      {agentText && <p>{agentText}</p>}
      {error && <p role="alert">{error}</p>}
      {caseId && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(380px, 1fr))',
            gap: 16,
          }}
        >
          {expected.map((id) => {
            const surface = ws.p.model.getSurface(id);
            if (surface) return <A2uiSurface key={id} surface={surface} />;
            return loading ? (
              <div key={id} aria-busy="true" aria-label={`Loading ${id}`} style={skeleton} />
            ) : null;
          })}
          {others.map((s) => (
            <A2uiSurface key={s.id} surface={s} />
          ))}
        </div>
      )}
    </section>
  );
}

const skeleton = { minHeight: 160, borderRadius: 8, background: '#e8e8ec' };
