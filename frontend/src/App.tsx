import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router';
import { A2uiSurface, MarkdownContext, type ReactCatalogComponent } from '@a2ui/react';
import { renderMarkdown } from '@a2ui/markdown-it';
import { MessageProcessor, type ProcessableMessage } from '@a2ui/web_core';
import { Alert, Button, Chip, Dropdown } from '@heroui/react';
import { AGENT_URL, sendToAgent } from './a2a';
import { onceReporter } from './onceReporter';
import { heroCatalog, SymbolIcon } from './catalog';
import { applyTheme, readTheme, saveTheme, type Theme, THEMES } from './theme';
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
const THEME_ICON = { system: 'contrast', light: 'light_mode', dark: 'dark_mode' } as const;
const VIEWS = { sar: 'SAR review', workspace: 'Workspace' } as const;
export type View = keyof typeof VIEWS;

/** The shell (top bar, case tabs, theme) around one view; the route picks `view` and the case. */
export default function App({ view = 'sar' }: { view?: View }) {
  const { caseId: routeCase = '' } = useParams();
  const location = useLocation();
  const known = CASES.includes(routeCase);
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [activeId, setActiveId] = useState<string>();
  const [error, setError] = useState<string>();
  const [agentText, setAgentText] = useState<string>();

  const [processor] = useState(() => {
    const p = new MessageProcessor<ReactCatalogComponent>(
      [heroCatalog],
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
    p.model.onError.subscribe(
      onceReporter((error) => {
        console.error('A2UI renderer error', error);
        sendToAgent({ a2ui: [{ version: '1.0', error }] }).then(apply, (e) =>
          console.error('Could not report the renderer error', e),
        );
      }),
    );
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

  // The route is the source of truth: open its case on mount, on a case change and on a click
  // on the active tab (a new location key); the createSurface de-dup keeps the live surface.
  // Once per navigation: StrictMode's second effect run must not send a concurrent `open`.
  const opened = useRef('');
  useEffect(() => {
    const key = `${routeCase}@${location.key}`;
    if (view !== 'sar' || !known || opened.current === key) return;
    opened.current = key;
    open(routeCase);
  }, [view, routeCase, location.key]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    applyTheme(theme);
    if (theme !== 'system') return;
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
    const follow = () => applyTheme('system');
    mq?.addEventListener('change', follow);
    return () => mq?.removeEventListener('change', follow);
  }, [theme]);
  const nextTheme = () => {
    const next = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
    saveTheme(next);
    setTheme(next);
  };

  const shown = known && view === 'sar' ? activeId : undefined;
  const surface = shown ? processor.p.model.getSurface(shown) : undefined;
  const caseId = shown?.replace(/^sar-/, '');
  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-20 flex h-(--topbar-height) items-center gap-6 border-b border-separator bg-surface px-6">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <SymbolIcon name="gavel" className="text-xl text-accent" />
          {view === 'sar' ? 'SAR narrative review' : 'AML workspace'}
        </div>
        <Chip color="danger" variant="primary" size="sm">
          SYNTHETIC DATA – POC
        </Chip>
        <nav aria-label="Views" className="flex gap-1">
          {Object.entries(VIEWS).map(([v, label]) => (
            <Link
              key={v}
              to={`/${v}/${known ? routeCase : CASES[0]}`}
              aria-current={v === view ? 'page' : undefined}
              className={`button button--sm ${v === view ? 'button--secondary' : 'button--ghost'}`}
            >
              {label}
            </Link>
          ))}
        </nav>
        <nav aria-label="Cases" className="flex gap-1">
          {CASES.map((id) => (
            <Link
              key={id}
              to={`/${view}/${id}`}
              aria-current={id === routeCase ? 'page' : undefined}
              className={`button button--sm ${id === routeCase ? 'button--tertiary' : 'button--ghost'}`}
            >
              {id}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-4">
          {caseId && (
            <Dropdown>
              <Dropdown.Trigger className="button button--sm button--secondary inline-flex items-center gap-1">
                Export
                <SymbolIcon name="expand_more" />
              </Dropdown.Trigger>
              <Dropdown.Popover placement="bottom end">
                <Dropdown.Menu aria-label="Export">
                  <Dropdown.Item href={`${AGENT_URL}/export/${caseId}?format=md`}>
                    Export narrative (MD)
                  </Dropdown.Item>
                  <Dropdown.Item href={`${AGENT_URL}/export/${caseId}?format=json`}>
                    Export narrative (JSON)
                  </Dropdown.Item>
                  <Dropdown.Item href={`${AGENT_URL}/audit/${caseId}`}>
                    Export audit trail
                  </Dropdown.Item>
                </Dropdown.Menu>
              </Dropdown.Popover>
            </Dropdown>
          )}
          <Button
            isIconOnly
            size="sm"
            variant="ghost"
            aria-label={`Theme: ${theme}`}
            onPress={nextTheme}
          >
            <SymbolIcon name={THEME_ICON[theme]} className="text-lg" />
          </Button>
          <span className="flex items-center gap-1.5 text-sm text-muted">
            <SymbolIcon name="shield_person" className="text-lg" />
            demo.investigator
          </span>
        </div>
      </header>
      <main className="mx-auto flex max-w-[1280px] flex-col gap-4 px-6 py-6">
        {view === 'sar' && agentText && (
          <Alert>
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{agentText}</Alert.Description>
            </Alert.Content>
          </Alert>
        )}
        {!known && (
          <Alert status="danger" role="alert">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Title>Unknown case {routeCase}</Alert.Title>
              <Alert.Description>Pick one of {CASES.join(', ')}.</Alert.Description>
            </Alert.Content>
          </Alert>
        )}
        {view === 'sar' && error && (
          <Alert status="danger" role="alert">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{error}</Alert.Description>
            </Alert.Content>
          </Alert>
        )}
        {view === 'workspace' && known && (
          <MarkdownContext.Provider value={renderPlainMarkdown}>
            <WorkspaceView caseId={routeCase} />
          </MarkdownContext.Provider>
        )}
        {view === 'sar' && !surface && known && !error && !agentText && (
          <p className="py-24 text-center text-sm text-muted">
            Open a case to review its SAR draft.
          </p>
        )}
        <MarkdownContext.Provider value={renderPlainMarkdown}>
          {surface && <A2uiSurface key={surface.id} surface={surface} />}
        </MarkdownContext.Provider>
      </main>
    </div>
  );
}
