import { Icon } from '@iconify/react/offline';
import icons from 'virtual:material-symbols';
import { ENUM_SYMBOLS, kebab } from './symbols';

/** `material-symbols:<name>` for a basic catalog Icon enum name; undefined for anything else. */
export function symbolFor(enumName: string): string | undefined {
  const symbol = Object.hasOwn(ENUM_SYMBOLS, enumName) ? ENUM_SYMBOLS[enumName] : undefined;
  return symbol && `material-symbols:${symbol}`;
}

/** A bundled Material Symbols icon (rounded), sized to the text; renders nothing if unknown. */
export function SymbolIcon({
  name,
  className = '',
  ...rest
}: {
  name: string;
  className?: string;
  'data-tone'?: string;
}) {
  const icon = icons[kebab(name.replace(/^material-symbols:/, ''))];
  return icon ? (
    <Icon icon={icon} aria-hidden {...rest} className={`size-[1.25em] shrink-0 ${className}`} />
  ) : null;
}
