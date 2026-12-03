import { useContext, useEffect, useState } from 'react';
import { Card as HeroCard, ProgressBar } from '@heroui/react';
import { createComponentImplementation, useMarkdownRenderer } from '@a2ui/react';
import { TextApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf, weightStyle } from './hints';
import { AccordionContext, hiddenByStickyPart, StickyContext } from './layout';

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
  const { hideWhenEmpty, progressBar, card, collapseWhen, stickyPart } = extensionsOf(p);
  // `collapseWhen`: closes its accordion Card whenever the text becomes that value (e.g. approved).
  const accordion = useContext(AccordionContext);
  const collapse = collapseWhen !== undefined && text === collapseWhen;
  useEffect(() => {
    if (collapse) accordion?.collapse();
  }, [collapse]); // eslint-disable-line react-hooks/exhaustive-deps -- only on the change
  if (hiddenByStickyPart(stickyPart, useContext(StickyContext))) return null;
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
  const [, done, total] = (progressBar && text.match(/(\d+)\s*\/\s*(\d+)/)) || [];
  if (total)
    return (
      <ProgressBar aria-label={text} value={+done} maxValue={+total} size="sm" className="gap-2">
        {body}
        <ProgressBar.Track>
          <ProgressBar.Fill />
        </ProgressBar.Track>
      </ProgressBar>
    );
  return card ? (
    <HeroCard>
      <HeroCard.Content>{body}</HeroCard.Content>
    </HeroCard>
  ) : (
    body
  );
});
