import { createComponentImplementation } from '@a2ui/react';
import { ColumnApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, extensionsOf, JUSTIFY, renderChildren, weightStyle } from './hints';

// `layout: "rail"`: a sticky rail (catalog.css).
export const Column = createComponentImplementation(ColumnApi, (p) => {
  const { props, buildChild } = p;
  const rail = extensionsOf(p).layout === 'rail';
  return (
    <div
      className={`flex min-w-0 flex-col gap-4 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'stretch']} ${rail ? 'a2-rail' : ''}`}
      style={weightStyle(props.weight)}
    >
      {renderChildren(buildChild, props.children as ChildRef[])}
    </div>
  );
});
