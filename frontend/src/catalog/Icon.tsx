import { createComponentImplementation } from '@a2ui/react';
import { IconApi } from '@a2ui/web_core/catalogs/basic/v1';
import { SymbolIcon, symbolFor } from './icons';

// Coloured by enum name through `data-tone` (index.css): status icons are bound to enum names (R3).
export const Icon = createComponentImplementation(IconApi, ({ props }) => {
  const name = typeof props.name === 'string' ? props.name : ''; // {svgPath} icons: not supported
  const symbol = symbolFor(name);
  return symbol ? <SymbolIcon name={symbol} data-tone={name} className="text-lg" /> : null;
});
