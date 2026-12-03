import { Input, Label, TextArea, TextField as HeroTextField } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { extensionsOf } from './hints';
import { RichText } from './RichText';
import { TextFieldApi } from '@a2ui/web_core/catalogs/basic/v1';
import { weightStyle } from './hints';

const TYPE = { number: 'number', obscured: 'password' } as const;

/**
 * Two-way bound: typing writes the bound data-model path through the binder's `setValue`.
 * `editedFlag` + `savedPath` hints: typing also writes `editedFlag` = (value != `savedPath`'s
 * value), so checks can compare the draft with the saved text (the basic catalog has no string
 * equality function). The server resets the flag with every section item it sends.
 */
export const TextField = createComponentImplementation(
  TextFieldApi,
  ({ props, accessibilityRef, validationErrorsRef, context, metadata }) =>
    // `richText: true`: a Markdown editor (bold, italic, lists) instead of the textarea.
    extensionsOf({ metadata }).richText ? (
      <RichText
        label={props.label}
        value={props.value ?? ''}
        onChange={props.setValue}
        invalid={props.isValid === false}
      />
    ) : (
      <HeroTextField
        value={props.value ?? ''}
        onChange={(v) => {
          props.setValue(v);
          const { editedFlag, savedPath } = extensionsOf({ metadata });
          if (typeof editedFlag === 'string' && typeof savedPath === 'string') {
            const { dataContext } = context;
            dataContext.set(
              editedFlag,
              v !== dataContext.dataModel.get(dataContext.resolvePath(savedPath)),
            );
          }
        }}
        isInvalid={props.isValid === false}
        style={weightStyle(props.weight)}
        className="w-full"
      >
        {/* `hideLabel`: the label is for assistive tech only (a sub-header shows it). */}
        <Label className={extensionsOf({ metadata }).hideLabel ? 'sr-only' : undefined}>
          {props.label}
        </Label>
        {props.variant === 'longText' ? (
          <TextArea
            ref={accessibilityRef}
            rows={3}
            placeholder={props.placeholder}
            className="[field-sizing:content]"
          />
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
