import { afterEach, expect, test, vi } from 'vitest';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

test('a trailing slash on the configured agent URLs is dropped', async () => {
  vi.stubEnv('VITE_AGENT_URL', 'http://localhost:8000/sar/');
  vi.stubEnv('VITE_ORCHESTRATOR_URL', 'http://localhost:8000/aml/orchestrator//');
  const { AGENT_URL } = await import('./a2a');
  const { ORCHESTRATOR_URL } = await import('./workspace/a2a');
  expect(AGENT_URL).toBe('http://localhost:8000/sar');
  expect(ORCHESTRATOR_URL).toBe('http://localhost:8000/aml/orchestrator');
});
