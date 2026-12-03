import { Input, Label, TextArea, TextField as HeroTextField } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { TextFieldApi } from '@a2ui/web_core/catalogs/basic/v1';
import { weightStyle } from './hints';

const TYPE = { number: 'number', obscured: 'password' } as const;

/** Two-way bound: typing writes the bound data-model path through the binder's `setValue`. */
export const TextField = createComponentImplementation(
  TextFieldApi,
  ({ props, accessibilityRef, validationErrorsRef }) => (
    <HeroTextField
      value={props.value ?? ''}
      onChange={props.setValue}
      isInvalid={props.isValid === false}
      style={weightStyle(props.weight)}
      className="w-full"
    >
      <Label>{props.label}</Label>
      {props.variant === 'longText' ? (
        <TextArea ref={accessibilityRef} rows={10} placeholder={props.placeholder} />
      ) : (
        <Input
          ref={accessibilityRef}
          placeholder={props.placeholder}
          type={TYPE[props.variant as keyof typeof TYPE] ?? 'text'}
        />
      )}
      {props.validationErrors?.length ? (
        <span ref={validationErrorsRef} className="text-xs text-danger">
          {props.validationErrors.join(' ')}
        </span>
      ) : null}
    </HeroTextField>
  ),
);
