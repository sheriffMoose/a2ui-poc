import { spawn, execSync, type ChildProcess } from 'node:child_process';
import { existsSync, readFileSync, rmSync, writeFileSync } from 'node:fs';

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

// PIDs and temp dirs, in a file the config names (AML_E2E_STATE), so globalTeardown can clean up
// after a crashed worker.
type State = { pids: number[]; dirs: string[] };
const STATE = () => process.env.AML_E2E_STATE!;
export const readState = (): State =>
  existsSync(STATE()) ? JSON.parse(readFileSync(STATE(), 'utf-8')) : { pids: [], dirs: [] };
export const track = (change: (s: State) => void) => {
  const s = readState();
  change(s);
  writeFileSync(STATE(), JSON.stringify(s));
};

/** Kills a process tree: `uv run` starts python as a child. Already gone is fine. */
export function killTree(pid: number) {
  try {
    if (process.platform === 'win32') execSync(`taskkill /pid ${pid} /T /F`, { stdio: 'ignore' });
    else process.kill(-pid, 'SIGTERM');
  } catch {
    // already exited
  }
}

export async function start(agent: Agent, db: string) {
  if (await answers(agent)) throw new Error(`:${PORTS[agent]} is taken (a stale ${agent}?)`);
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
    detached: process.platform !== 'win32', // its own process group, so killTree reaches python
  });
  let stderr = '';
  child.on('error', (e) => (stderr += `\ncould not spawn uv (is it on PATH?): ${e.message}`));
  child.stderr!.on('data', (d) => (stderr = (stderr + d).slice(-2000)));
  running.set(agent, child);
  if (child.pid) track((s) => s.pids.push(child.pid!));
  for (const t = Date.now(); Date.now() - t < 60_000;) {
    if (child.exitCode !== null || !child.pid) break;
    if (await answers(agent)) return;
    await sleep(250);
  }
  await sleep(50); // a spawn failure reports on the next tick
  throw new Error(`${agent} did not start on :${PORTS[agent]}\n${stderr}`);
}

export async function stop(agent: Agent) {
  const child = running.get(agent);
  running.delete(agent);
  if (!child?.pid || child.exitCode !== null) return;
  const exited = new Promise((r) => child.once('exit', r));
  killTree(child.pid);
  await Promise.race([exited, sleep(10_000)]);
  track((s) => (s.pids = s.pids.filter((p) => p !== child.pid)));
  // The port is free once the card stops answering.
  for (const t = Date.now(); await answers(agent); await sleep(100))
    if (Date.now() - t > 10_000) throw new Error(`${agent} still answers on :${PORTS[agent]}`);
}

export const stopAll = () => Promise.all([...running.keys()].map(stop));

/** globalTeardown: kill whatever a worker left running and remove its temp dirs. */
export default function teardown() {
  const s = readState();
  s.pids.forEach(killTree);
  for (const d of s.dirs) rmSync(d, { recursive: true, force: true });
  rmSync(STATE(), { force: true });
}
