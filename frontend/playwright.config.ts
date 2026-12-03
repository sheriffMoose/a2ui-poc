import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { defineConfig } from '@playwright/test';

// Own ports and fresh SQLite files, so the run never touches a dev server, sar.db or aml.db.
// Set once in the main process; workers inherit it instead of making their own.
process.env.SAR_E2E_DB ??= join(mkdtempSync(join(tmpdir(), 'sar-e2e-')), 'sar.db');
const BACKEND = 'http://localhost:10015';
const SAR = `${BACKEND}/sar`;

export default defineConfig({
  testDir: 'e2e',
  timeout: 120_000,
  use: { baseURL: 'http://localhost:5184', viewport: { width: 1280, height: 900 } },
  webServer: [
    {
      // Every agent in one process (main.py), each under its own prefix.
      command: 'uv run python main.py',
      cwd: '../backend',
      url: `${SAR}/.well-known/agent-card.json`,
      env: {
        PORT: '10015',
        LLM_MODE: 'mock',
        SAR_DB: process.env.SAR_E2E_DB,
        AML_DB: join(dirname(process.env.SAR_E2E_DB), 'aml.db'),
      },
    },
    {
      // --bypass-lock: a dev server may already be running from this folder on :5180.
      command: 'npx vite --port 5184 --strictPort --bypass-lock',
      url: 'http://localhost:5184',
      env: { VITE_AGENT_URL: SAR, VITE_ORCHESTRATOR_URL: `${BACKEND}/aml/orchestrator` },
    },
  ],
});
