import { useContext } from 'react';
import { Accordion } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { ColumnApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, extensionsOf, JUSTIFY, renderChildren, weightStyle } from './hints';
import {
  AccordionContext,
  DiffViewContext,
  hiddenByStickyPart,
  StickyContext,
  useShowIf,
} from './layout';

// Hints: `layout: "rail"` (a sticky rail, catalog.css), `accordionBody: true` (the panel of its
// accordion List item), `scroll: "capped"` (at most ~38vh, scrolling inside), `stickyPart` and
// `showIf` (see layout.ts).
export const Column = createComponentImplementation(ColumnApi, (p) => {
  const { props, buildChild, context } = p;
  const accordion = useContext(AccordionContext);
  const condensed = useContext(StickyContext);
  const { layout, accordionBody, stickyPart, showIf, scroll, diffView } = extensionsOf(p);
  const shownView = useContext(DiffViewContext);
  if (!useShowIf(context, showIf) || hiddenByStickyPart(stickyPart, condensed)) return null;
  // `diffView`: only the view its `diffViews` Modal shows.
  if (diffView !== undefined && shownView !== undefined && diffView !== shownView) return null;
  const column = (
    <div
      className={`flex min-w-0 flex-col gap-4 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'stretch']} ${layout === 'rail' ? 'a2-rail' : ''} ${scroll === 'capped' ? 'a2-scroll-capped' : ''} ${diffView === 'sideBySide' ? 'a2-diff-side' : ''}`}
      style={weightStyle(props.weight)}
    >
      {renderChildren(buildChild, props.children as ChildRef[])}
    </div>
  );
  return accordionBody && accordion ? (
    <Accordion.Panel>
      <Accordion.Body>{column}</Accordion.Body>
    </Accordion.Panel>
  ) : (
    column
  );
});
