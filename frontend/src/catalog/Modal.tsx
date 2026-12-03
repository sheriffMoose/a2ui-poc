import { createContext, useState } from 'react';
import { Modal as HeroModal } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { ModalApi } from '@a2ui/web_core/catalogs/basic/v1';
import { renderChild } from './hints';

/**
 * Set inside a Modal's trigger: every Button in the trigger opens the modal after dispatching its
 * own action. The trigger renders as-is (no wrapper button, so no <button> in <button>).
 */
export const ModalTriggerContext = createContext<(() => void) | undefined>(undefined);

export const Modal = createComponentImplementation(ModalApi, ({ props, buildChild }) => {
  const [isOpen, setOpen] = useState(false);
  return (
    <>
      <ModalTriggerContext.Provider value={() => setOpen(true)}>
        {renderChild(buildChild, props.trigger)}
      </ModalTriggerContext.Provider>
      <HeroModal.Backdrop isOpen={isOpen} onOpenChange={setOpen}>
        <HeroModal.Container size="lg">
          <HeroModal.Dialog aria-label="Details">
            <HeroModal.CloseTrigger />
            {/* Buttons in the content must not reopen this modal or open an outer one. */}
            <ModalTriggerContext.Provider value={undefined}>
              <HeroModal.Body className="pt-2">{renderChild(buildChild, props.content)}</HeroModal.Body>
            </ModalTriggerContext.Provider>
          </HeroModal.Dialog>
        </HeroModal.Container>
      </HeroModal.Backdrop>
    </>
  );
});
