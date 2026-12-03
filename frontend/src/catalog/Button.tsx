import { useContext } from 'react';
import { Button as HeroButton } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { ButtonApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf, renderChild, weightStyle } from './hints';
import { ModalTriggerContext } from './Modal';

const VARIANT = { primary: 'primary', default: 'secondary', borderless: 'ghost' } as const;

export const Button = createComponentImplementation(ButtonApi, (p) => {
  const { props, buildChild, validationErrorsRef } = p;
  const openModal = useContext(ModalTriggerContext);
  const disabled = props.isValid === false;
  if (disabled && extensionsOf(p).hideWhenDisabled) return null;
  const errors = disabled ? props.validationErrors : undefined;
  return (
    <span className="inline-flex flex-col items-start gap-1" style={weightStyle(props.weight)}>
      <HeroButton
        size="sm"
        variant={VARIANT[props.variant ?? 'default']}
        isDisabled={disabled}
        onPress={() => {
          props.action();
          openModal?.();
        }}
        className="[&_p]:m-0"
      >
        {props.child && renderChild(buildChild, props.child)}
      </HeroButton>
      {errors?.length ? (
        <span ref={validationErrorsRef} className="text-xs text-muted">
          {errors.join(' ')}
        </span>
      ) : null}
    </span>
  );
});
