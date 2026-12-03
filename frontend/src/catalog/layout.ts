import { createContext } from 'react';

/** From an accordion Card (`accordion: true`) to its header Row, body Column and status Text. */
export const AccordionContext = createContext<
  { open: boolean; toggle: () => void; collapse: () => void } | undefined
>(undefined);

/** From a `layout: "stickyHeader"` Card: whether it is condensed (scrolled past its height). */
export const StickyContext = createContext<boolean | undefined>(undefined);

/** `stickyPart: "condensed" | "full"`: hidden in the other state of the sticky header. */
export const hiddenByStickyPart = (part: unknown, condensed: boolean | undefined) =>
  condensed !== undefined && (part === 'condensed' ? !condensed : part === 'full' && condensed);
