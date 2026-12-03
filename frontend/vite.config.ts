/// <reference types="vitest/config" />
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, type Plugin } from 'vite';
import { ENUM_SYMBOLS, kebab, SHELL_SYMBOLS } from './src/catalog/symbols.ts';

type IconSet = {
  icons: Record<string, object>;
  aliases: Record<string, { parent: string }>;
  width: number;
  height: number;
};

// `virtual:material-symbols`: just the icons we map (rounded style), taken from the installed
// @iconify-json package at build time, so the app never calls the Iconify API and works offline.
function materialSymbols(): Plugin {
  const id = 'virtual:material-symbols';
  return {
    name: 'material-symbols',
    resolveId: (source) => (source === id ? '\0' + id : undefined),
    load(source) {
      if (source !== '\0' + id) return;
      const file = createRequire(import.meta.url).resolve('@iconify-json/material-symbols/icons.json');
      const set: IconSet = JSON.parse(readFileSync(file, 'utf8'));
      const find = (name: string): object | undefined => {
        const alias = set.aliases[name];
        return alias ? { ...find(alias.parent), ...alias, parent: undefined } : set.icons[name];
      };
      const out: Record<string, object> = {};
      for (const name of new Set([...Object.values(ENUM_SYMBOLS), ...SHELL_SYMBOLS].map(kebab))) {
        const body = find(`${name}-rounded`) ?? find(name);
        if (!body) throw new Error(`material-symbols has no icon '${name}'`);
        out[name] = { width: set.width, height: set.height, ...body };
      }
      return `export default ${JSON.stringify(out)};`;
    },
  };
}

// 5173 is taken on the study machine; fail loudly instead of drifting to another port.
export default defineConfig({
  plugins: [react(), tailwindcss(), materialSymbols()],
  server: { port: 5180, strictPort: true },
  preview: { port: 5180, strictPort: true, host: true },
  test: { environment: 'jsdom', include: ['src/**/*.test.tsx'] },
});
