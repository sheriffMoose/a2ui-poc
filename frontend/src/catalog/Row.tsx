import { useContext } from 'react';
import { Accordion } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { RowApi } from '@a2ui/web_core/catalogs/basic/v1';
import { ALIGN, type ChildRef, extensionsOf, JUSTIFY, renderChildren, weightStyle } from './hints';
import { AccordionContext, useDataValue, useShowIf } from './layout';

/**
 * Hints: `accordionHeader: true | "<data path>"` inside an accordion List item (its trigger: the
 * whole row plus the HeroUI indicator; a path names the trigger with that value only, e.g. the
 * section title, so description and badges stay out of its accessible name); `showIf: "<data path>"` (rendered only while that value is truthy).
 */
export const Row = createComponentImplementation(RowApi, (p) => {
  const { props, buildChild, context } = p;
  const accordion = useContext(AccordionContext);
  const { accordionHeader, showIf, inline } = extensionsOf(p);
  const shown = useShowIf(context, showIf);
  const name = useDataValue(
    context,
    typeof accordionHeader === 'string' ? accordionHeader : undefined,
  );
  if (!shown) return null;
  if (inline) return <span>{renderChildren(buildChild, props.children as ChildRef[])}</span>;
  const row = (
    <div
      className={`flex flex-row flex-wrap gap-2 ${JUSTIFY[props.justify ?? 'start']} ${ALIGN[props.align ?? 'center']} ${accordionHeader && accordion ? 'flex-1' : ''}`}
      style={weightStyle(props.weight)}
    >
      {renderChildren(buildChild, props.children as ChildRef[])}
    </div>
  );
  return accordionHeader && accordion ? (
    <Accordion.Heading>
      <Accordion.Trigger className="gap-3" aria-label={typeof name === 'string' ? name : undefined}>
        {row}
        <Accordion.Indicator />
      </Accordion.Trigger>
    </Accordion.Heading>
  ) : (
    row
  );
});
