import { createComponentImplementation } from '@a2ui/react';
import { IconApi } from '@a2ui/web_core/catalogs/basic/v1';
import { SymbolIcon, symbolFor } from './icons';

// Status colours by enum name (status icons are bound to enum names, see the spec's R3).
const TONE: Record<string, string> = {
  check: 'text-success',
  error: 'text-danger',
  warning: 'text-warning',
  close: 'text-muted',
  info: 'text-muted',
};

export const Icon = createComponentImplementation(IconApi, ({ props }) => {
  const name = typeof props.name === 'string' ? props.name : ''; // {svgPath} icons: not supported
  const symbol = symbolFor(name);
  return symbol ? <SymbolIcon name={symbol} className={`text-lg ${TONE[name] ?? ''}`} /> : null;
});
