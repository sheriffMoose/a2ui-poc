import { useContext } from 'react';
import { Button as HeroButton } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { ButtonApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf, renderChild, weightStyle } from './hints';
import { ModalContext } from './Modal';

const VARIANT = { primary: 'primary', default: 'secondary', borderless: 'ghost' } as const;
const CHIP = 'h-6 rounded-full bg-surface-secondary px-2.5 text-xs tabular-nums text-foreground';

export const Button = createComponentImplementation(ButtonApi, (p) => {
  const { props, buildChild, validationErrorsRef } = p;
  const { open, close } = useContext(ModalContext);
  const { hideWhenDisabled, chip, modalAction, quietChecks } = extensionsOf(p);
  const disabled = props.isValid === false;
  if (disabled && hideWhenDisabled) return null;
  const errors = disabled ? props.validationErrors : undefined;
  return (
    <span className="inline-flex flex-col items-start gap-1" style={weightStyle(props.weight)}>
      <HeroButton
        size="sm"
        variant={chip ? 'tertiary' : VARIANT[props.variant ?? 'default']}
        isDisabled={disabled}
        onPress={() => {
          props.action();
          open?.();
          if (modalAction === 'save' || modalAction === 'cancel') close?.(modalAction === 'cancel');
        }}
        className={`[&_p]:m-0 [&_p]:leading-none ${chip ? CHIP : ''}`}
      >
        {props.child && renderChild(buildChild, props.child)}
      </HeroButton>
      {/* `quietChecks`: the reason stays available to assistive tech and as a tooltip only. */}
      {errors?.length && !hideWhenDisabled ? (
        <span
          ref={validationErrorsRef}
          data-validation
          className={quietChecks ? 'sr-only' : 'w-0 text-xs whitespace-nowrap text-muted'}
        >
          {errors.join(' ')}
        </span>
      ) : null}
    </span>
  );
});
