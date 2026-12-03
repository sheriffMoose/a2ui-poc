import { createComponentImplementation } from '@a2ui/react';
import { ColumnApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, extensionsOf, JUSTIFY, renderChildren, weightStyle } from './hints';

// `layout: "rail"`: sticks under the top bar; its last child (the audit log) scrolls inside it.
const RAIL =
  'a2-rail sticky top-[calc(var(--topbar-height)+1.5rem)] max-h-[calc(100vh-var(--topbar-height)-3rem)] self-start';

export const Column = createComponentImplementation(ColumnApi, (p) => {
  const { props, buildChild } = p;
  const rail = extensionsOf(p).layout === 'rail';
  return (
    <div
      className={`flex min-w-0 flex-col gap-4 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'stretch']} ${rail ? RAIL : ''}`}
      style={weightStyle(props.weight)}
    >
      {renderChildren(buildChild, props.children as ChildRef[])}
    </div>
  );
});
