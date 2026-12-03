import { Label, ListBox, Select } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { ChoicePickerApi } from '@a2ui/web_core/catalogs/basic/v1';
import { weightStyle } from './hints';

/**
 * A HeroUI Select. Bound to a string list as the basic catalog defines it; single choice only
 * (`mutuallyExclusive`): a `multipleSelection` picker keeps the first selected value.
 * shortcut: no multi-select or `filterable` search; add them when a surface needs them.
 */
export const ChoicePicker = createComponentImplementation(
  ChoicePickerApi,
  ({ props, accessibilityRef, validationErrorsRef }) => (
    <Select
      selectedKey={props.value?.[0] ?? null}
      onSelectionChange={(key) => props.setValue(key === null ? [] : [String(key)])}
      isInvalid={props.isValid === false}
      placeholder="Choose…"
      style={weightStyle(props.weight)}
      className="w-full"
    >
      {props.label ? <Label>{props.label}</Label> : null}
      <Select.Trigger ref={accessibilityRef}>
        <Select.Value />
        <Select.Indicator />
      </Select.Trigger>
      <Select.Popover>
        <ListBox>
          {props.options.map((o) => (
            <ListBox.Item key={o.value} id={o.value} textValue={o.label}>
              {o.label}
            </ListBox.Item>
          ))}
        </ListBox>
      </Select.Popover>
      {props.validationErrors?.length ? (
        <span ref={validationErrorsRef} className="text-xs text-danger">
          {props.validationErrors.join(' ')}
        </span>
      ) : null}
    </Select>
  ),
);
