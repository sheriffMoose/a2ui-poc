import { useContext } from 'react';
import { Button as HeroButton } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { ButtonApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf, renderChild, weightStyle } from './hints';
import { ModalContext } from './Modal';

const VARIANT = { primary: 'primary', default: 'secondary', borderless: 'ghost' } as const;
const CHIP = 'h-6 min-w-0 gap-1 rounded-full px-2 text-xs tabular-nums [&_svg]:size-3.5';
// Compact: section actions, header and dialog buttons alike.
const COMPACT = 'h-7 gap-1.5 px-3 text-[0.8125rem] [&_svg]:size-4';

export const Button = createComponentImplementation(ButtonApi, (p) => {
  const { props, buildChild, validationErrorsRef } = p;
  const { open, close } = useContext(ModalContext);
  const { hideWhenDisabled, chip, modalAction, quietChecks } = extensionsOf(p);
  const disabled = props.isValid === false;
  if (disabled && hideWhenDisabled) return null;
  const errors = disabled ? props.validationErrors : undefined;
  const reason = errors?.length ? errors.join(' ') : undefined;
  const button = (
    <HeroButton
      size="sm"
      // Buttons that open a modal (in a Modal's trigger) are outlined, chips included.
      variant={open ? 'outline' : chip ? 'tertiary' : VARIANT[props.variant ?? 'default']}
      isDisabled={disabled}
      onPress={() => {
        props.action();
        open?.();
        if (modalAction === 'save' || modalAction === 'cancel') close?.(modalAction === 'cancel');
      }}
      className={`[&_p]:m-0 [&_p]:leading-none ${chip ? CHIP : COMPACT}`}
    >
      {props.child && renderChild(buildChild, props.child)}
    </HeroButton>
  );
  return (
    <span className="inline-flex flex-col items-start gap-1" style={weightStyle(props.weight)}>
      {quietChecks && reason ? (
        // `quietChecks`: the reason is a tooltip (native, on a wrapper: a disabled button gets no
        // hover) and screen-reader text, not text under the button.
        <span title={reason} className="inline-flex [&_button:disabled]:pointer-events-none">
          {button}
          <span ref={validationErrorsRef} className="sr-only">
            {reason}
          </span>
        </span>
      ) : (
        button
      )}
      {reason && !hideWhenDisabled && !quietChecks ? (
        <span
          ref={validationErrorsRef}
          data-validation
          className="w-0 text-xs whitespace-nowrap text-muted"
        >
          {reason}
        </span>
      ) : null}
    </span>
  );
});
