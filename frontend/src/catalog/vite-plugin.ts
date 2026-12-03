import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import type { Plugin } from 'vite';
import { CATALOG_SYMBOLS, ENUM_SYMBOLS, kebab } from './symbols.ts';

type IconSet = {
  icons: Record<string, object>;
  aliases: Record<string, { parent: string }>;
  width: number;
  height: number;
};

/**
 * `virtual:material-symbols`: the catalog's icons plus the app's `extra` ones (Material Symbols
 * names, rounded style), taken from the installed @iconify-json package at build time, so the app
 * never calls the Iconify API and works offline.
 */
export function materialSymbols({ extra = [] }: { extra?: string[] } = {}): Plugin {
  const id = 'virtual:material-symbols';
  return {
    name: 'material-symbols',
    resolveId: (source) => (source === id ? '\0' + id : undefined),
    load(source) {
      if (source !== '\0' + id) return;
      const file = createRequire(import.meta.url).resolve(
        '@iconify-json/material-symbols/icons.json',
      );
      const set: IconSet = JSON.parse(readFileSync(file, 'utf8'));
      const find = (name: string): object | undefined => {
        const alias = set.aliases[name];
        return alias ? { ...find(alias.parent), ...alias, parent: undefined } : set.icons[name];
      };
      const out: Record<string, object> = {};
      for (const name of new Set(
        [...Object.values(ENUM_SYMBOLS), ...CATALOG_SYMBOLS, ...extra].map(kebab),
      )) {
        const body = find(`${name}-rounded`) ?? find(name);
        if (!body) throw new Error(`material-symbols has no icon '${name}'`);
        out[name] = { width: set.width, height: set.height, ...body };
      }
      return `export default ${JSON.stringify(out)};`;
    },
  };
}
