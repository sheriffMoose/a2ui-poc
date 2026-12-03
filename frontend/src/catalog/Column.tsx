import { useContext } from 'react';
import { createComponentImplementation } from '@a2ui/react';
import { ColumnApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, extensionsOf, JUSTIFY, renderChildren, weightStyle } from './hints';
import { AccordionContext, hiddenByStickyPart, StickyContext } from './layout';

// Hints: `layout: "rail"` (a sticky rail, catalog.css), `accordionBody: true` (hidden while its
// accordion Card is closed), `stickyPart` (see layout.ts).
export const Column = createComponentImplementation(ColumnApi, (p) => {
  const { props, buildChild } = p;
  const accordion = useContext(AccordionContext);
  const condensed = useContext(StickyContext);
  const { layout, accordionBody, stickyPart } = extensionsOf(p);
  if (accordionBody && accordion && !accordion.open) return null;
  if (hiddenByStickyPart(stickyPart, condensed)) return null;
  return (
    <div
      className={`flex min-w-0 flex-col gap-4 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'stretch']} ${layout === 'rail' ? 'a2-rail' : ''}`}
      style={weightStyle(props.weight)}
    >
      {renderChildren(buildChild, props.children as ChildRef[])}
    </div>
  );
});
