import { createComponentImplementation } from '@a2ui/react';
import { ColumnApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, JUSTIFY, renderChildren, weightStyle } from './hints';

export const Column = createComponentImplementation(ColumnApi, ({ props, buildChild }) => (
  <div
    className={`flex min-w-0 flex-col gap-3 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'stretch']}`}
    style={weightStyle(props.weight)}
  >
    {renderChildren(buildChild, props.children as ChildRef[])}
  </div>
));
