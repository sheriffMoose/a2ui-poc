import { useContext, useEffect, useRef, useState } from 'react';
import { Chip } from '@heroui/react';
import { createComponentImplementation, useMarkdownRenderer } from '@a2ui/react';
import { TextApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf, weightStyle } from './hints';
import { SymbolIcon } from './icons';
import { AccordionContext, hiddenByStickyPart, StickyContext, useShowIf } from './layout';

/** Markdown through the app's renderer (MarkdownContext), which sanitizes and strips links/images. */
export const Text = createComponentImplementation(TextApi, (p) => {
  const { props } = p;
  const render = useMarkdownRenderer();
  const text = props.text ?? '';
  const [html, setHtml] = useState<string>();
  useEffect(() => {
    let live = true;
    render?.(text).then((h) => live && setHtml(h));
    return () => {
      live = false;
    };
  }, [render, text]);
  const { hideWhenEmpty, badge, collapseWhen, stickyPart, diff, showIf } = extensionsOf(p);
  // `collapseWhen`: closes its accordion item when the text becomes that value (e.g. a status in
  // a list such as "approved|rejected") and reopens it when the text leaves it.
  const accordion = useContext(AccordionContext);
  const collapse =
    typeof collapseWhen === 'string' ? collapseWhen.split('|').includes(text) : undefined;
  const wasCollapsed = useRef(false);
  useEffect(() => {
    if (collapse === undefined) return;
    if (collapse || wasCollapsed.current) accordion?.setOpen(!collapse);
    wasCollapsed.current = collapse;
  }, [collapse]); // eslint-disable-line react-hooks/exhaustive-deps -- only on the change
  const shown = useShowIf(p.context, showIf);
  const condensed = useContext(StickyContext);
  if (!shown || hiddenByStickyPart(stickyPart, condensed)) return null;
  // `diff: "equal" | "insert" | "delete"`: a plain-text span (never Markdown, so fragments can't
  // form links or markup), styled by op in catalog.css.
  if (typeof diff === 'string') return <span className={`a2-diff a2-diff--${diff}`}>{text}</span>;
  if (hideWhenEmpty && !text.trim()) return null;
  const caption = props.variant === 'caption';
  const body = (
    <div
      className={`a2-md ${caption ? 'text-xs text-muted' : 'text-sm text-foreground'}`}
      style={weightStyle(props.weight)}
      {...(render && html !== undefined
        ? { dangerouslySetInnerHTML: { __html: html } }
        : { children: render ? null : text })}
    />
  );
  if (badge)
    return (
      <Chip size="sm" variant="soft" color={badgeColor(text)} className="gap-1">
        {badgeIcon(text) && <SymbolIcon name={badgeIcon(text)!} className="text-sm" />}
        {text.charAt(0).toUpperCase() + text.slice(1)}
      </Chip>
    );
  return body;
});

/**
 * `badge: true`: the text as a HeroUI Chip, coloured from the resolved text: danger for
 * unsupported/rejected, a screening hit or high risk, a True match or Escalate; warning for a
 * possible hit, medium risk, Needs info or Request more info; success for verified/approved, low
 * risk, a False match, Close – no concern or a complete `N/N`; default otherwise;
 * statuses and validations get a start icon (`badgeIcon`).
 */
export function badgeColor(text: string): 'danger' | 'warning' | 'success' | 'default' {
  const t = text.toLowerCase();
  const [, done, total] = t.match(/(\d+)\s*\/\s*(\d+)/) ?? [];
  if (/unsupported|rejected/.test(t)) return 'danger';
  // AML workspace: screening decisions and dispositions.
  if (/true match|escalate/.test(t)) return 'danger';
  if (/needs info|more info/.test(t)) return 'warning';
  if (/false match|no concern/.test(t)) return 'success';
  // AML workspace: screening levels and risk ratings ("possible hit" before "hit").
  if (/\b(possible|medium)\b/.test(t)) return 'warning';
  if (/\b(hit|high)\b/.test(t)) return 'danger';
  if (/\blow\b/.test(t)) return 'success';
  if (total) return done === total ? 'success' : 'default';
  return /verified|supported|approved/.test(t) ? 'success' : 'default';
}

const BADGE_ICONS: Record<string, string> = {
  draft: 'edit',
  approved: 'check_circle',
  rejected: 'cancel',
  verified: 'verified',
};

/** The badge's start icon, by its value (status or validation); none for other texts. */
export function badgeIcon(text: string): string | undefined {
  const t = text.toLowerCase();
  return BADGE_ICONS[t] ?? (/unsupported claim/.test(t) ? 'error' : undefined);
}
