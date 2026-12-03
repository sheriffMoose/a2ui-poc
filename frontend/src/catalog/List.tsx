import { createComponentImplementation } from '@a2ui/react';
import { ListApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, renderChildren, weightStyle } from './hints';

export const List = createComponentImplementation(ListApi, ({ props, buildChild }) => (
  <div
    className={`flex gap-4 ${props.direction === 'horizontal' ? 'flex-row' : 'flex-col'} ${ALIGN[props.align ?? 'stretch']}`}
    style={weightStyle(props.weight)}
  >
    {renderChildren(buildChild, props.children as ChildRef[])}
  </div>
));
