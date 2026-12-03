import { useContext } from 'react';
import { createComponentImplementation } from '@a2ui/react';
import { RowApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, extensionsOf, JUSTIFY, renderChildren, weightStyle } from './hints';
import { AccordionContext } from './layout';

/** `accordionHeader: true` inside an accordion Card: a disclosure button toggling the body. */
export const Row = createComponentImplementation(RowApi, (p) => {
  const { props, buildChild } = p;
  const accordion = useContext(AccordionContext);
  const header = extensionsOf(p).accordionHeader ? accordion : undefined;
  return (
    <div
      className={`flex flex-row flex-wrap gap-2 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'center']} ${header ? 'a2-accordion-header' : ''}`}
      style={weightStyle(props.weight)}
      {...(header && {
        role: 'button',
        tabIndex: 0,
        'aria-expanded': header.open,
        onClick: header.toggle,
        onKeyDown: (e: React.KeyboardEvent) => {
          if (e.key !== 'Enter' && e.key !== ' ') return;
          e.preventDefault();
          header.toggle();
        },
      })}
    >
      {renderChildren(buildChild, props.children as ChildRef[])}
    </div>
  );
});
