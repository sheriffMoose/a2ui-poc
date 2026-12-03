import { useState } from 'react';
import { Accordion } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { ListApi } from '@a2ui/web_core/catalogs/basic/v1';
import {
  ALIGN,
  type ChildRef,
  extensionsOf,
  renderChild,
  renderChildren,
  weightStyle,
} from './hints';
import { AccordionContext } from './layout';

const keyOf = (ref: ChildRef, i: number) =>
  typeof ref === 'string' ? `${ref}-${i}` : ref.basePath;

/**
 * `accordion: true`: one HeroUI Accordion, each child an item (several may be open; all start
 * open). Inside an item, a Row tagged `accordionHeader` is the trigger and a Column tagged
 * `accordionBody` the panel; a Text tagged `collapseWhen` opens or closes its item.
 */
export const List = createComponentImplementation(ListApi, (p) => {
  const { props, buildChild } = p;
  const refs = props.children as ChildRef[];
  const [closed, setClosed] = useState<ReadonlySet<string>>(new Set());
  const { accordion, inline, scroll } = extensionsOf(p);
  // `inline: true`: children flow as inline text (the Diff dialog's segment runs).
  if (inline) return <p className="a2-inline">{renderChildren(buildChild, refs)}</p>;
  // `scroll: "end"`: the list scrolls inside its own box, pinned to the newest (last) item.
  if (scroll === 'end')
    return (
      <div className="a2-scroll-end" style={weightStyle(props.weight)}>
        <div className="flex flex-col gap-4">{renderChildren(buildChild, refs)}</div>
      </div>
    );
  if (!accordion)
    return (
      <div
        className={`flex gap-4 ${props.direction === 'horizontal' ? 'flex-row' : 'flex-col'} ${ALIGN[props.align ?? 'stretch']}`}
        style={weightStyle(props.weight)}
      >
        {renderChildren(buildChild, refs)}
      </div>
    );
  const keys = refs.map(keyOf);
  const setOpen = (key: string, open: boolean) =>
    setClosed((c) => {
      if (open !== c.has(key)) return c;
      const next = new Set(c);
      if (open) next.delete(key);
      else next.add(key);
      return next;
    });
  return (
    <Accordion
      allowsMultipleExpanded
      variant="surface"
      expandedKeys={keys.filter((k) => !closed.has(k))}
      onExpandedChange={(expanded) => setClosed(new Set(keys.filter((k) => !expanded.has(k))))}
      style={weightStyle(props.weight)}
    >
      {refs.map((ref, i) => (
        <Accordion.Item key={keys[i]} id={keys[i]}>
          <AccordionContext.Provider
            value={{ open: !closed.has(keys[i]), setOpen: (o) => setOpen(keys[i], o) }}
          >
            {renderChild(buildChild, ref)}
          </AccordionContext.Provider>
        </Accordion.Item>
      ))}
    </Accordion>
  );
});
