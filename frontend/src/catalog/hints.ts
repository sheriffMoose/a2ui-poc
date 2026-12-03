import type { A2uiMetadata } from '@a2ui/web_core';
import { createElement, Fragment, type ReactNode } from 'react';

/** Presentation hints the agent puts in `"@metadata": {"extensions": {...}}` (see DECISIONS.md). */
export const extensionsOf = (props: { metadata?: A2uiMetadata }): Record<string, unknown> =>
  (props.metadata?.extensions as Record<string, unknown> | undefined) ?? {};

/** A resolved child reference: a component id, or an id + data path for template items. */
export type ChildRef = string | { id: string; basePath: string };

export const renderChild = (
  buildChild: (id: string, basePath?: string) => ReactNode,
  ref: ChildRef,
) => (typeof ref === 'string' ? buildChild(ref) : buildChild(ref.id, ref.basePath));

/** A Row/Column/List's children, keyed. */
export const renderChildren = (
  buildChild: (id: string, basePath?: string) => ReactNode,
  refs: ChildRef[],
) =>
  refs.map((ref, i) =>
    createElement(
      Fragment,
      { key: typeof ref === 'string' ? `${ref}-${i}` : `${ref.id}@${ref.basePath}` },
      renderChild(buildChild, ref),
    ),
  );

/** flex-grow from a component's `weight`, as the basic catalog defines it. */
export const weightStyle = (weight?: number) =>
  weight === undefined ? undefined : { flexGrow: weight, flexBasis: 0, minWidth: 0 };

export const JUSTIFY: Record<string, string> = {
  start: 'justify-start',
  center: 'justify-center',
  end: 'justify-end',
  spaceBetween: 'justify-between',
  spaceAround: 'justify-around',
  spaceEvenly: 'justify-evenly',
  stretch: 'justify-stretch',
};

export const ALIGN: Record<string, string> = {
  start: 'items-start',
  center: 'items-center',
  end: 'items-end',
  stretch: 'items-stretch',
};
