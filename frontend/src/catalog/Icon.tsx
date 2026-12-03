import { Tooltip } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { IconApi } from '@a2ui/web_core/catalogs/basic/v1';
import { extensionsOf } from './hints';
import { GradientIcon, SymbolIcon, symbolFor } from './icons';

/**
 * Coloured by enum name through `data-tone` (catalog.css): status icons are bound to enum names
 * (R3). `tone: "ai"`: filled with the AI gradient, labelled and with a tooltip "AI-generated".
 */
export const Icon = createComponentImplementation(IconApi, (p) => {
  const { props } = p;
  const name = typeof props.name === 'string' ? props.name : ''; // {svgPath} icons: not supported
  const symbol = symbolFor(name);
  if (!symbol) return null;
  if (extensionsOf(p).tone === 'ai')
    return (
      <Tooltip delay={300}>
        <Tooltip.Trigger className="inline-flex" tabIndex={0}>
          <GradientIcon name={symbol} label="AI-generated" className="text-xl" />
        </Tooltip.Trigger>
        <Tooltip.Content>AI-generated</Tooltip.Content>
      </Tooltip>
    );
  return <SymbolIcon name={symbol} data-tone={name} className="text-lg" />;
});
