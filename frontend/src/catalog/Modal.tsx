import { createContext, useState } from 'react';
import { Button as HeroButton, Modal as HeroModal } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import type { SurfaceComponentsModel } from '@a2ui/web_core';
import { ModalApi } from '@a2ui/web_core/catalogs/basic/v1';
import { renderChild } from './hints';

/**
 * Set inside a Modal's trigger: every Button in the trigger opens the modal after dispatching its
 * own action. Reset to undefined inside the content so its Buttons don't reopen it.
 */
export const ModalTriggerContext = createContext<(() => void) | undefined>(undefined);

/** Whether the component `id` is, or contains, a Button (not looking into Modal contents). */
function containsButton(
  components: SurfaceComponentsModel,
  id: unknown,
  seen = new Set(),
): boolean {
  const model = typeof id === 'string' && !seen.has(id) ? components.get(id) : undefined;
  if (!model) return false;
  seen.add(id);
  if (model.type === 'Button') return true;
  const { child, trigger, children } = model.properties;
  const kids = Array.isArray(children) ? children : [children?.componentId];
  return [child, trigger, ...kids].some((k) => containsButton(components, k, seen));
}

/**
 * Trigger contract (never a <button> in a <button>):
 * - trigger contains a Button (e.g. a Row of evidence chips): rendered as-is; each Button opens the
 *   modal after dispatching its own action;
 * - otherwise (e.g. Row[Icon, Text]): the Modal wraps the trigger in its own HeroUI button.
 */
export const Modal = createComponentImplementation(ModalApi, ({ props, buildChild, context }) => {
  const [isOpen, setOpen] = useState(false);
  const raw = context.componentModel.properties.trigger;
  const trigger = renderChild(buildChild, props.trigger);
  return (
    <>
      {containsButton(context.surfaceComponents, raw) ? (
        <ModalTriggerContext.Provider value={() => setOpen(true)}>
          {trigger}
        </ModalTriggerContext.Provider>
      ) : (
        <HeroButton
          size="sm"
          variant="secondary"
          onPress={() => setOpen(true)}
          className="[&_p]:m-0"
        >
          {trigger}
        </HeroButton>
      )}
      <HeroModal.Backdrop isOpen={isOpen} onOpenChange={setOpen}>
        <HeroModal.Container size="lg">
          <HeroModal.Dialog aria-label="Details">
            <HeroModal.CloseTrigger />
            <ModalTriggerContext.Provider value={undefined}>
              <HeroModal.Body className="pt-2">
                {renderChild(buildChild, props.content)}
              </HeroModal.Body>
            </ModalTriggerContext.Provider>
          </HeroModal.Dialog>
        </HeroModal.Container>
      </HeroModal.Backdrop>
    </>
  );
});
