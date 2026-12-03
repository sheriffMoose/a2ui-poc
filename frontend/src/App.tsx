import { useState } from 'react';
import { A2uiSurface, MarkdownContext, type ReactCatalogComponent } from '@a2ui/react';
import { renderMarkdown } from '@a2ui/markdown-it';
import { MessageProcessor, type ProcessableMessage } from '@a2ui/web_core';
import { basicCatalog } from '@a2ui/web_core/catalogs/basic/v1';
import { AGENT_URL, sendToAgent } from './a2a';
import WorkspaceView from './workspace/WorkspaceView';

// Model- or investigator-written text must not make the browser fetch URLs or offer links:
// drop images, keep a link's text. (DOMParser does not load images; renderMarkdown already sanitizes.)
const renderPlainMarkdown: typeof renderMarkdown = async (value, options) => {
  const doc = new DOMParser().parseFromString(await renderMarkdown(value, options), 'text/html');
  doc.querySelectorAll('img').forEach((img) => img.remove());
  doc.querySelectorAll('a').forEach((a) => a.replaceWith(...a.childNodes));
  return doc.body.innerHTML;
};

const CASES = ['CASE-001', 'CASE-002', 'CASE-003'];

export default function App() {
  const [view, setView] = useState<'sar' | 'workspace'>('sar');
  const [activeId, setActiveId] = useState<string>();
  const [error, setError] = useState<string>();
  const [agentText, setAgentText] = useState<string>();

  const [processor] = useState(() => {
    const p = new MessageProcessor<ReactCatalogComponent>(
      [basicCatalog],
      async (action) => {
        try {
          apply(await sendToAgent({ a2ui: [{ version: '1.0', action }] }));
        } catch (e) {
          setError(String(e)); // e.g. backend down: the click must not fail silently
        }
      },
      { version: '1.0' },
    );
    // Renderer errors go to the console and to the agent (which logs and audits them). The model's
    // onError sees render-time errors such as UNKNOWN_COMPONENT_TYPE, which the processor's
    // errorHandler never receives, as well as message-processing errors.
    p.model.onError.subscribe((error) => {
      console.error('A2UI renderer error', error);
      sendToAgent({ a2ui: [{ version: '1.0', error }] }).then(apply, (e) =>
        console.error('Could not report the renderer error', e),
      );
    });
    // A repeated createSurface for an existing id is an error, so drop it and keep the live surface.
    const apply = ({ a2ui, text }: { a2ui: object[]; text: string }) => {
      // Text-only replies (e.g. "needs an A2UI renderer") would otherwise vanish.
      setAgentText(text || undefined);
      const fresh = a2ui.filter((m) => {
        const id = (m as { createSurface?: { surfaceId: string } }).createSurface?.surfaceId;
        if (id) setActiveId(id);
        return !(id && p.model.getSurface(id));
      });
      p.processMessages(fresh as ProcessableMessage[]);
    };
    return { p, apply };
  });

  const open = async (caseId: string) => {
    setError(undefined);
    try {
      processor.apply(await sendToAgent({ text: `open ${caseId}` }));
    } catch (e) {
      setError(String(e));
    }
  };

  const surface = activeId ? processor.p.model.getSurface(activeId) : undefined;
  const caseId = activeId?.replace(/^sar-/, '');
  return (
    <main
      style={{ fontFamily: 'system-ui, sans-serif', maxWidth: 960, margin: '0 auto', padding: 16 }}
    >
      <div style={{ background: '#b00020', color: 'white', padding: '6px 12px', fontWeight: 600 }}>
        SYNTHETIC DATA – POC
      </div>
      <p>
        Signed in as <code>demo.investigator</code>
      </p>
      <nav style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        <button onClick={() => setView('sar')} aria-pressed={view === 'sar'}>
          SAR review
        </button>
        <button onClick={() => setView('workspace')} aria-pressed={view === 'workspace'}>
          Workspace
        </button>
      </nav>
      <MarkdownContext.Provider value={renderPlainMarkdown}>
        {view === 'workspace' ? <WorkspaceView /> : sarView()}
      </MarkdownContext.Provider>
    </main>
  );

  function sarView() {
    return (
      <>
        <nav style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
          {CASES.map((id) => (
            <button key={id} onClick={() => open(id)} aria-pressed={activeId === `sar-${id}`}>
              {id}
            </button>
          ))}
        </nav>
        {agentText && <p>{agentText}</p>}
        {error && <p role="alert">{error}</p>}
        {surface && <A2uiSurface key={surface.id} surface={surface} />}
        {caseId && (
          <nav style={{ display: 'flex', gap: 16, marginTop: 16 }}>
            <a href={`${AGENT_URL}/export/${caseId}?format=md`}>Export narrative (MD)</a>
            <a href={`${AGENT_URL}/export/${caseId}?format=json`}>Export narrative (JSON)</a>
            <a href={`${AGENT_URL}/audit/${caseId}`}>Export audit trail</a>
          </nav>
        )}
      </>
    );
  }
}
