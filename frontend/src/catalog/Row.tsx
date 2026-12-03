import { createComponentImplementation } from '@a2ui/react';
import { RowApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, JUSTIFY, renderChildren, weightStyle } from './hints';

export const Row = createComponentImplementation(RowApi, ({ props, buildChild }) => (
  <div
    className={`flex flex-row flex-wrap gap-2 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'center']}`}
    style={weightStyle(props.weight)}
  >
    {renderChildren(buildChild, props.children as ChildRef[])}
  </div>
));
