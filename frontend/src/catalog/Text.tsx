import { useEffect, useState } from 'react';
import { createComponentImplementation, useMarkdownRenderer } from '@a2ui/react';
import { TextApi } from '@a2ui/web_core/catalogs/basic/v1';
import { weightStyle } from './hints';

/** Markdown through the app's renderer (MarkdownContext), which sanitizes and strips links/images. */
export const Text = createComponentImplementation(TextApi, ({ props }) => {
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
  const caption = props.variant === 'caption';
  return (
    <div
      className={`a2-md ${caption ? 'text-xs text-muted' : 'text-sm text-foreground'}`}
      style={weightStyle(props.weight)}
      {...(render && html !== undefined
        ? { dangerouslySetInnerHTML: { __html: html } }
        : { children: render ? null : text })}
    />
  );
});
