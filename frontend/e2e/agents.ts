import { spawn, execSync, type ChildProcess } from 'node:child_process';

// The four prompt-5 agents as separate standalone processes (one can be stopped, as with
// `docker compose stop`). Playwright's webServer entries can only be stopped all at once.
export const PORTS = { orchestrator: 10190, screening: 10191, kyc: 10192, adverse_media: 10193 };
export type Agent = keyof typeof PORTS;
export const ORCHESTRATOR = `http://localhost:${PORTS.orchestrator}`;

const card = (agent: Agent) => `http://localhost:${PORTS[agent]}/.well-known/agent-card.json`;
const running = new Map<Agent, ChildProcess>();
const answers = (agent: Agent) =>
  fetch(card(agent)).then(
    (r) => r.ok,
    () => false,
  );
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function start(agent: Agent, db: string) {
  const env = {
    ...process.env,
    PORT: String(PORTS[agent]),
    LLM_MODE: 'mock',
    AML_DB: db,
    AGENT_CARDS: JSON.stringify({
      screening: card('screening'),
      kyc: card('kyc'),
      adverse_media: card('adverse_media'),
    }),
  };
  const child = spawn('uv', ['run', 'python', '-m', `app.aml.${agent}`], {
    cwd: '../backend',
    env,
    stdio: ['ignore', 'ignore', 'pipe'],
    detached: process.platform !== 'win32', // its own process group, so stop() reaches python
  });
  let stderr = '';
  child.stderr!.on('data', (d) => (stderr = (stderr + d).slice(-2000)));
  running.set(agent, child);
  for (const t = Date.now(); Date.now() - t < 60_000;) {
    if (child.exitCode !== null) break;
    if (await answers(agent)) return;
    await sleep(250);
  }
  throw new Error(`${agent} did not start on :${PORTS[agent]}\n${stderr}`);
}

/** Kills the agent's whole process tree (`uv run` starts python as a child). */
export async function stop(agent: Agent) {
  const child = running.get(agent);
  running.delete(agent);
  if (!child || child.exitCode !== null) return;
  const exited = new Promise((r) => child.once('exit', r));
  if (process.platform === 'win32')
    execSync(`taskkill /pid ${child.pid} /T /F`, { stdio: 'ignore' });
  else process.kill(-child.pid!, 'SIGTERM');
  await exited;
  // The port is free once the card stops answering.
  while (await answers(agent)) await sleep(100);
}

export const stopAll = () => Promise.all([...running.keys()].map(stop));
