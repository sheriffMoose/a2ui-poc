import { createContext, useSyncExternalStore } from 'react';
import type { ComponentContext } from '@a2ui/web_core';

/** From an accordion List item (`accordion: true`) to its header Row, body Column and Text. */
export const AccordionContext = createContext<
  { open: boolean; setOpen: (open: boolean) => void } | undefined
>(undefined);

export type DiffView = 'suggested' | 'sideBySide';
/** From a `diffViews` Modal to its `diffView` Columns: the view shown (undefined outside one). */
export const DiffViewContext = createContext<DiffView | undefined>(undefined);

/** From a `layout: "stickyHeader"` Card: whether it is condensed (scrolled past its height). */
export const StickyContext = createContext<boolean | undefined>(undefined);

/** `stickyPart: "condensed" | "full"`: hidden in the other state of the sticky header. */
export const hiddenByStickyPart = (part: unknown, condensed: boolean | undefined) =>
  condensed !== undefined && (part === 'condensed' ? !condensed : part === 'full' && condensed);

/**
 * `showIf: "<data path>"` (Row, Column): whether to render, i.e. the live value at that path
 * (relative to the component's data context) is truthy. True when the hint is absent.
 */
export function useShowIf(context: ComponentContext, path: unknown): boolean {
  const value = useDataValue(context, path); // always called: hook order
  return path === undefined || Boolean(value);
}

/** The live value at `path` (relative to the component's data context); undefined without one. */
export function useDataValue(context: ComponentContext, path: unknown): unknown {
  const { dataContext } = context;
  const abs = typeof path === 'string' ? dataContext.resolvePath(path) : undefined;
  const value = useSyncExternalStore(
    (onChange) => {
      if (!abs) return () => {};
      const sub = dataContext.dataModel.subscribe(abs, onChange);
      return () => sub.unsubscribe();
    },
    () => (abs ? dataContext.dataModel.get(abs) : undefined),
  );
  return value;
}
