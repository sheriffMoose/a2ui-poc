import { createContext, useId, useRef, useState } from 'react';
import { Button as HeroButton, Modal as HeroModal } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import type { ComponentModel, SurfaceComponentsModel } from '@a2ui/web_core';
import { ModalApi } from '@a2ui/web_core/catalogs/basic/v1';
import { renderChild } from './hints';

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
 * Content: a Button tagged `modalAction: "save"` closes it after its action; `"cancel"` and any
 * other dismissal (Esc, backdrop, close icon) restore the content's TextField and ChoicePicker
 * values first.
 */
export const Modal = createComponentImplementation(ModalApi, ({ props, buildChild, context }) => {
  const [isOpen, setOpen] = useState(false);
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
          variant="secondary"
          onPress={open}
          className="[&_p]:m-0 [&_p]:leading-none"
        >
          {trigger}
        </HeroButton>
      )}
      <HeroModal.Backdrop isOpen={isOpen} onOpenChange={(o) => (o ? open() : close(true))}>
        <HeroModal.Container size="lg">
          {/* Named by its first heading; "Details" only while it has none. */}
          <HeroModal.Dialog aria-label="Details" aria-labelledby={titleId}>
            <HeroModal.CloseTrigger />
            <ModalContext.Provider value={{ close }}>
              <HeroModal.Body className="pt-2">
                <div ref={labelByHeading}>{renderChild(buildChild, props.content)}</div>
              </HeroModal.Body>
            </ModalContext.Provider>
          </HeroModal.Dialog>
        </HeroModal.Container>
      </HeroModal.Backdrop>
    </>
  );
});
