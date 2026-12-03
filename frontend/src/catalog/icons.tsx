import { useId } from 'react';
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

/** A bundled icon filled with the AI gradient (purple to blue); unique gradient id per use. */
export function GradientIcon({
  name,
  label,
  className = '',
}: {
  name: string;
  label: string;
  className?: string;
}) {
  const id = useId().replace(/:/g, '');
  const icon = icons[kebab(name.replace(/^material-symbols:/, ''))];
  if (!icon) return null;
  const body = icon.body.replace(/currentColor/g, `url(#${id})`);
  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${icon.width ?? 24} ${icon.height ?? 24}`}
      className={`size-[1.25em] shrink-0 ${className}`}
    >
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#8b5cf6" />
          <stop offset="1" stopColor="#3b82f6" />
        </linearGradient>
      </defs>
      <g fill={`url(#${id})`} dangerouslySetInnerHTML={{ __html: body }} />
    </svg>
  );
}
