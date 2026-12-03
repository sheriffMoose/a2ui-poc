import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { defineConfig } from '@playwright/test';
import { ORCHESTRATOR } from './e2e/agents.ts';

// Own ports and fresh SQLite files, so the run never touches a dev server, sar.db or aml.db.
// Set once in the main process; workers inherit it instead of making their own.
process.env.SAR_E2E_DB ??= join(mkdtempSync(join(tmpdir(), 'sar-e2e-')), 'sar.db');
// Prompt 5's spawned agents and temp dirs, for globalTeardown (e2e/agents.ts).
process.env.AML_E2E_STATE ??= join(tmpdir(), `aml-e2e-${process.pid}.json`);
const BACKEND = 'http://localhost:10015';
const SAR = `${BACKEND}/sar`;

export default defineConfig({
  testDir: 'e2e',
  timeout: 120_000,
  globalTeardown: './e2e/agents.ts',
  use: { viewport: { width: 1280, height: 900 } },
  projects: [
    // Prompt 4 (SAR review) against main.py.
    { name: 'sar', testMatch: 'demo.spec.ts', use: { baseURL: 'http://localhost:5184' } },
    // Prompt 5: the spec spawns its own standalone agents (e2e/agents.ts); Vite on :5203 talks
    // to that orchestrator. Its single-process check uses main.py through :5184.
    {
      name: 'workspace',
      testMatch: 'workspace.spec.ts',
      use: { baseURL: 'http://localhost:5203' },
    },
  ],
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
    {
      command: 'npx vite --port 5203 --strictPort --bypass-lock',
      url: 'http://localhost:5203',
      env: { VITE_AGENT_URL: SAR, VITE_ORCHESTRATOR_URL: ORCHESTRATOR },
    },
  ],
});
