import { createContext, useId, useRef, useState } from 'react';
import { Button as HeroButton, Modal as HeroModal, Tooltip } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import type { ComponentModel, SurfaceComponentsModel } from '@a2ui/web_core';
import { ModalApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf, renderChild } from './hints';
import { SymbolIcon } from './icons';
import { type DiffView, DiffViewContext } from './layout';

/**
 * What a Button inside a Modal reads: in the trigger, `open`; in the content, `close`, where
 * `restore` puts the content's text fields back to their values at open time (Cancel).
 */
export const ModalContext = createContext<{
  open?: () => void;
  close?: (restore: boolean) => void;
}>({});

/** The component `id` and everything under it, not looking into Modal contents. */
function* subtree(
  components: SurfaceComponentsModel,
  id: unknown,
  seen = new Set(),
): Generator<ComponentModel> {
  const model = typeof id === 'string' && !seen.has(id) ? components.get(id) : undefined;
  if (!model) return;
  seen.add(id);
  yield model;
  const { child, trigger, children } = model.properties;
  const kids = Array.isArray(children) ? children : [children?.componentId];
  for (const k of [child, trigger, ...kids]) yield* subtree(components, k, seen);
}

/**
 * Trigger contract (never a <button> in a <button>):
 * - trigger contains a Button (e.g. a Row of evidence chips, the audit Diff button): rendered
 *   as-is; each Button opens the modal after dispatching its own action;
 * - otherwise (e.g. Row[Icon, Text]): the Modal wraps the trigger in its own HeroUI button.
 * Either way the opener is an outlined button (HeroUI `outline` variant).
 * Content: a Button tagged `modalAction: "save"` closes it after its action; `"cancel"` and any
 * other dismissal (Esc, backdrop, close icon) restore the content's TextField and ChoicePicker
 * values first.
 */
export const Modal = createComponentImplementation(ModalApi, (p) => {
  const { props, buildChild, context } = p;
  const [isOpen, setOpen] = useState(false);
  // `diffViews: true`: one `diffView` Column at a time, switched by a header icon toggle.
  const diffViews = Boolean(extensionsOf(p).diffViews);
  const [view, setView] = useState<DiffView>('suggested');
  const saved = useRef<[string, unknown][]>([]);
  const { componentModel, surfaceComponents: components, dataContext } = context;
  const ofType = (id: unknown, type: string) =>
    [...subtree(components, id)].filter((m) => m.type === type);

  const open = () => {
    // Snapshot the bound fields so Cancel can undo typing (a client-side data-model write).
    saved.current = [
      ...ofType(componentModel.properties.content, 'TextField'),
      ...ofType(componentModel.properties.content, 'ChoicePicker'),
    ]
      .map((m) => m.properties.value?.['@path'])
      .filter((p): p is string => typeof p === 'string')
      .map((p) => dataContext.resolvePath(p))
      .map((p) => [p, dataContext.dataModel.get(p)]);
    setView('suggested');
    setOpen(true);
  };
  const close = (restore: boolean) => {
    if (restore) saved.current.forEach(([p, v]) => dataContext.set(p, v));
    setOpen(false);
  };

  // Markdown renders asynchronously: tag the first heading with the dialog's label id once it shows.
  const titleId = useId();
  const labelByHeading = (body: HTMLElement | null) => {
    const tag = () => {
      const h = body?.querySelector('h1, h2, h3, h4');
      if (h) h.id = titleId;
      return Boolean(h);
    };
    if (body && !tag()) {
      const watch = new MutationObserver(() => tag() && watch.disconnect());
      watch.observe(body, { childList: true, subtree: true });
    }
  };

  const trigger = renderChild(buildChild, props.trigger);
  return (
    <>
      {ofType(componentModel.properties.trigger, 'Button').length ? (
        <ModalContext.Provider value={{ open }}>{trigger}</ModalContext.Provider>
      ) : (
        <HeroButton
          size="sm"
          variant="outline"
          onPress={open}
          className="h-7 gap-1.5 px-3 text-[0.8125rem] [&_p]:m-0 [&_p]:leading-none [&_svg]:size-4"
        >
          {trigger}
        </HeroButton>
      )}
      <HeroModal.Backdrop isOpen={isOpen} onOpenChange={(o) => (o ? open() : close(true))}>
        <HeroModal.Container size="lg">
          {/* Named by its first heading; "Details" only while it has none. */}
          <HeroModal.Dialog
            aria-label="Details"
            aria-labelledby={titleId}
            className={diffViews ? 'a2-diff-modal' : undefined}
            style={diffViews ? DIFF_SIZE : undefined}
          >
            <HeroModal.CloseTrigger />
            {diffViews && <DiffViewToggle view={view} onChange={setView} />}
            <ModalContext.Provider value={{ close }}>
              <DiffViewContext.Provider value={diffViews ? view : undefined}>
                <HeroModal.Body className="pt-2">
                  <div ref={labelByHeading}>{renderChild(buildChild, props.content)}</div>
                </HeroModal.Body>
              </DiffViewContext.Provider>
            </ModalContext.Provider>
          </HeroModal.Dialog>
        </HeroModal.Container>
      </HeroModal.Backdrop>
    </>
  );
});

/** The Diff dialog's fixed size; the body scrolls. */
const DIFF_SIZE = { width: '600px', maxWidth: 'calc(100vw - 2rem)', height: '80vh' };

const NEXT: Record<DiffView, { view: DiffView; label: string; icon: string }> = {
  suggested: { view: 'sideBySide', label: 'Side by side', icon: 'view_column' },
  sideBySide: { view: 'suggested', label: 'Suggested edits', icon: 'view_agenda' },
};

/** The diff dialog's header toggle, beside the close button: shows the view it switches to. */
function DiffViewToggle({ view, onChange }: { view: DiffView; onChange: (v: DiffView) => void }) {
  const next = NEXT[view];
  return (
    <Tooltip delay={300}>
      <HeroButton
        isIconOnly
        size="sm"
        variant="ghost"
        aria-label={next.label}
        className="a2-diff-toggle"
        onPress={() => onChange(next.view)}
      >
        <SymbolIcon name={next.icon} className="text-lg" />
      </HeroButton>
      <Tooltip.Content>{next.label}</Tooltip.Content>
    </Tooltip>
  );
}
