# SAR Narrative Review (A2UI POC)

**SYNTHETIC DATA – POC.** A Python A2A agent drafts the 7 sections of a Suspicious Activity Report
(SAR) narrative and sends an [A2UI v1.0](https://a2ui.org) surface; a React app renders it with the
basic catalog only. The investigator (`demo.investigator`) approves, edits, regenerates or rejects
each section, then assembles and exports the SAR. Every action is audited in SQLite.

Why the pieces are the way they are: [DECISIONS.md](./DECISIONS.md).

## Setup

Needs Python 3.13 with [uv](https://docs.astral.sh/uv/), and Node 22.

```bash
cd backend && uv sync && cd ..
cd frontend && npm install && npx playwright install chromium && cd ..
```

## Run

```bash
make dev            # every agent in one process on :8000 + Vite on :5180, Ctrl+C stops both
```

Then open http://localhost:5180 (it goes to `/sar/CASE-001`; each case has its own URL, e.g. `/sar/CASE-002`).

Without `make`: `cd backend && uv run python ../scripts/dev.py dev` (same as `make dev`), or run the
two halves in two terminals:

```bash
cd backend && uv run python main.py   # all agents on :8000 (override with PORT)
cd frontend && npm run dev
```

`main.py` is one FastAPI app with each agent's app mounted under a prefix. Each keeps its own agent
card at `<prefix>/.well-known/agent-card.json` and JSON-RPC at `<prefix>/` (the card's interface URL
includes the prefix); `GET /health` lists them. The orchestrator still calls the specialists over A2A
HTTP, on the same server. Under uvicorn directly: `uv run uvicorn --factory main:create --port 8000`
(set `PORT` to the same port, since it builds the card URLs and the allowlist).

| Agent | Prefix | Standalone |
|---|---|---|
| SAR review (prompt 4) | `/sar` | `python -m app.sar`, :10002 |
| orchestrator | `/aml/orchestrator` | `python -m app.aml.orchestrator`, :10100 |
| screening | `/aml/screening` | `python -m app.aml.screening`, :10101 |
| kyc | `/aml/kyc` | `python -m app.aml.kyc`, :10102 |
| adverse_media | `/aml/adverse_media` | `python -m app.aml.adverse_media`, :10103 |

Standalone: one process per agent, each on its own port with today's URLs. Use it (or compose) for
the prompt-5 agent-down demo: single-process mode cannot stop one agent. Point the frontend at it
with `VITE_AGENT_URL=http://localhost:10002` and `VITE_ORCHESTRATOR_URL=http://localhost:10100`.

```bash
cd backend && uv run python -m app.aml.orchestrator    # :10100
cd backend && uv run python -m app.aml.screening       # :10101
cd backend && uv run python -m app.aml.kyc             # :10102
cd backend && uv run python -m app.aml.adverse_media   # :10103
```

With Docker (one container per agent, see [Prompt 5](#prompt-5-multi-agent-aml-investigator-workspace)):

```bash
docker compose up --build   # orchestrator :10100, sar :10002, frontend (vite preview) :5180
```

## Tests

```bash
make test   # backend pytest + frontend Vitest
make e2e    # Playwright, mock mode: both demo scripts (prompt 4 below, prompt 5 further down)
```

`make e2e` starts its own backend (`main.py` on port 10015, `LLM_MODE=mock`, fresh temporary DBs) and
Vite (port 5184), so it never touches a running dev server or `backend/sar.db`. The `workspace`
project (prompt 5) also spawns the four agents as separate processes on 10190-10193 and its own Vite
on 5203. Without `make`: `cd frontend && npx playwright test --trace off` (one project:
`--project sar` or `--project workspace`).

## Environment variables

| Variable | Where | Default | What |
|---|---|---|---|
| `LLM_MODE` | backend | `mock` | `mock`: canned, deterministic drafts, fully offline. `live`: the ADK `sar_drafter` agent writes the text. |
| `LLM_MODEL` | backend | – | Live mode: the LiteLLM model, e.g. `openai/<name>` for an on-prem OpenAI-compatible endpoint, or `gemini/gemini-...` as a dev fallback. |
| `OPENAI_API_BASE`, `OPENAI_API_KEY` | backend | – | The on-prem OpenAI-compatible endpoint and its key (with `LLM_MODEL=openai/...`). |
| `GEMINI_API_KEY` | backend | – | Dev fallback only (with `LLM_MODEL=gemini/...`). No Google Cloud project is needed. |
| `PORT` | backend | `8000` (`main.py`); standalone: the agent's port, e.g. `10002` | Port of the A2A server. |
| `HOST` | backend | `localhost` | Bind address (`0.0.0.0` in Docker). |
| `SAR_DB` | backend | `backend/sar.db` | SQLite file. |
| `AML_DB` | backend | `backend/data/aml.db` | Prompt 5's SQLite file (seeded on first use), shared by its agents. |
| `PUBLIC_URL` | backend, standalone | `http://localhost:<PORT>/` | The JSON-RPC URL an agent's card advertises (compose: `http://kyc_agent:10102/`). |
| `SPECIALIST_TIMEOUT_S` | orchestrator | `5` | Per-specialist call timeout; past it, that panel becomes an error card. |
| `AGENT_CARDS` | backend | `main.py`: `http://localhost:<PORT>/aml/<agent>/.well-known/agent-card.json`; standalone: ports 10101-10103 | The orchestrator's allowlist, JSON `{agent: card URL}`. |
| `VITE_AGENT_URL` | frontend, build time | `http://localhost:8000/sar` | Where the browser sends SAR A2A requests (export/audit links too). |
| `VITE_ORCHESTRATOR_URL` | frontend, build time | `http://localhost:8000/aml/orchestrator` | Where the Workspace view sends A2A requests (audit export too). |

## Demo script

1. Open case 1 (structuring). The agent drafts all 7 sections.
2. Show one draft with an unsupported claim. Its Approve button is blocked.
3. Regenerate it with "only use cited deposits". It is now fully supported, so approve it.
4. Edit the Why text inline and click Approve with changes. The audit log shows the edit (Diff button) and the approve.
5. Approve the rest (approved sections fold away), then Generate SAR narrative from the sticky case header (the narrative appears in the case card) and export the narrative + audit trail.
6. Close with the architecture slide: the agent sends JSON from an approved catalog, rendered natively in React.

In mock mode the unsupported draft in step 2 is the **What** section of `CASE-001`. The Export menu
in the top bar holds "Export narrative (MD)", "Export narrative (JSON)" and "Export audit trail"
(`GET /export/{case_id}?format=md|json`, `GET /audit/{case_id}`).

## Architecture

HeroUI renders the basic catalog: same agent JSON, bank design system (screenshots in
[docs/screenshots](./docs/screenshots)).

Known POC limits of the HeroUI catalog: Regenerate / Reject triggers put a `div` (Row) inside
a `<button>`; the audit log shows raw action names (`approve_blocked_unsaved_edit`); the stock
fallback for the 8 unused basic types is untested; a modal's Cancel restores only text fields
directly in its content (not inside a nested List).

```mermaid
flowchart LR
  subgraph Browser
    UI["React app<br/>@a2ui/react A2uiSurface"] <--> MP["MessageProcessor<br/>basic catalog v1.0 only"]
  end
  MP -- "action / error<br/>A2A JSON-RPC, DataPart application/a2ui+json" --> EX
  EX -- "createSurface / updateDataModel" --> MP
  subgraph Backend["Python A2A agent"]
    EX["SarExecutor"] --> AC["actions.handle<br/>validate payload, case/section ownership"]
    AC --> DR["drafter<br/>mock or ADK LlmAgent + LiteLlm"]
    AC --> VA["validator<br/>figures vs cited TXN/KYC ids"]
    AC --> ST[("store<br/>SQLite: cases, sections, audit")]
    EX --> UIB["ui.py<br/>builds the surface deterministically"]
  end
  UI -. "GET /export, GET /audit" .-> ST
```

The agent sends JSON that names only components from the approved basic catalog, and the browser
renders them natively in React. The LLM writes section text only; it never chooses components.
Unknown components are dropped, logged in the browser console and reported back to the agent, which
logs and audits them as `renderer_error`.

## Known limits

- The validator checks only figures in the formats it knows (amounts like `$1,234.56`, dates
  `YYYY-MM-DD`, counts like `14 deposits`). Other figures, and non-numeric prose without citations,
  pass as supported.
- Regenerate in mock mode changes the text only for `CASE-001` What; other sections return the same
  canned draft (the audit log still records the regeneration).
- The SQLite file keeps drafts between runs. After changing the seed data or the mock drafts, stop
  the backend and delete `backend/sar.db`.
- Sentence splitting (validator and diff) happens only on a period followed by whitespace.
- CORS allows `http://localhost:*` only: open the UI at `localhost`, not `127.0.0.1`.
- A rejected section can be approved directly, without changes (a deliberate POC choice).
- `docker compose up` was verified on the Windows study machine (Docker Desktop, 2026-12-03):
  both views, and the prompt-5 agent-down demo.

# Prompt 5: Multi-agent AML investigator workspace

**SYNTHETIC DATA – POC.** Four A2A agents (an orchestrator and three specialists: screening, KYC,
adverse media) each send A2UI v1.0 surfaces into one React host at `/workspace/:caseId`. The host
renders them with the HeroUI basic catalog plus one custom AML component, `CounterpartyNetwork`.
Every action goes through the orchestrator, which routes it to the agent that owns the surface and
audits it. Decisions: [docs/prompt-5-DECISIONS.md](./docs/prompt-5-DECISIONS.md).

## Setup

Same as prompt 4 (`uv sync` in `backend/`, `npm install` in `frontend/`). The AML database
(`backend/data/aml.db`, or `AML_DB`) is created and seeded from `backend/data/seed/aml/` on first use.
Stop the agents and delete it to start over.

## Run

Three ways, all in mock mode by default:

```bash
make dev          # single process: every agent in main.py on :8000 + Vite :5180
make dev-agents   # standalone: orchestrator, screening, kyc as processes + Vite :5180
make agent        # ...and adverse_media in a second terminal (Ctrl+C there = agent down)
make up           # Docker: one container per agent (docker compose up --build)
```

Then open http://localhost:5180/workspace/CASE-002.

`make dev` and `make dev-agents` run `scripts/dev.py`, which starts the processes and kills their
whole trees on Ctrl+C (also on Windows). Without `make` (e.g. PowerShell):

```bash
cd backend
uv run python ../scripts/dev.py dev-agents   # orchestrator, screening, kyc + Vite (WEB_PORT moves it)
uv run python -m app.aml.adverse_media       # second terminal: the agent you stop for step 5
```

## Ports

| Service | Single process (`main.py`) | Standalone / compose |
|---|---|---|
| orchestrator | `:8000/aml/orchestrator` | `:10100` (published by compose) |
| screening | `:8000/aml/screening` | `:10101` (compose: `screening_agent`, not published) |
| kyc | `:8000/aml/kyc` | `:10102` (compose: `kyc_agent`, not published) |
| adverse_media | `:8000/aml/adverse_media` | `:10103` (compose: `adverse_media_agent`, not published) |
| SAR review (prompt 4) | `:8000/sar` | `:10002` |
| web (Vite / vite preview) | `:5180` | `:5180` |

In compose, the browser reaches only the orchestrator (`localhost:10100`) and SAR (`localhost:10002`).
The specialists live on the compose network only. Each one's card advertises its compose hostname
(`PUBLIC_URL=http://kyc_agent:10102/`). The orchestrator's allowlist (`AGENT_CARDS`) lists those
card URLs and checks that every interface URL on a card has the same origin as the card. All agents
share one `aml.db` on the `aml-data` volume.

## Demo script

1. Open `/workspace/CASE-002`. Skeletons show first, then the summary, screening, KYC, adverse
   media, network and disposition panels stream in, each as soon as its agent answers.
2. In the network graph, the red node, Corvane Shipping Ltd, is the screening hit (it fuzzy-matches
   Korvane Shipping Ltd on the synthetic sanctions list). Click it (on the graph or in the node list
   under it) to see its transactions.
3. Adjudicate the hit as **True match** with a reason. The orchestrator routes the action to
   `screening_agent` and audits it (`adjudicate_hit`, owning agent `screening`).
4. Mark both articles **Relevant**. Then write a disposition reason and click **Escalate to SAR**.
   Before the adjudication it was blocked: the gate needs every screening hit adjudicated.
5. Take adverse media down and open `CASE-003`:
   - compose: `docker compose stop adverse_media_agent`;
   - standalone: Ctrl+C in the `make agent` terminal (or stop that process).

   The adverse media panel becomes an error card with **Retry** while the other panels work. Bring
   the agent back (`docker compose start adverse_media_agent`, or `make agent`) and click Retry: the
   panel replaces the card. Single-process mode (`make dev`) cannot stop one agent: use standalone or
   compose for this step.
6. **Export audit trail** (top right): the JSON lists `adjudicate_hit`, `mark_article` and
   `disposition` for CASE-002, and `retry_agent` for CASE-003. Close with the architecture diagram
   below: 4 independent agents, A2A between them, A2UI to one native React host, and a catalog that
   is the security boundary.

`frontend/e2e/workspace.spec.ts` runs this script end to end (standalone agents, one killed and
restarted by the test), plus one CASE-002 open through `main.py`.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    Host["React host<br/>WorkspaceView + MessageProcessor"]
    Cat["Catalogs<br/>HeroUI basic v1.0 + AML CounterpartyNetwork"]
    Host --- Cat
  end
  Host -- "A2A JSON-RPC SendStreamingMessage<br/>open case, actions, errors" --> Orch
  Orch -- "streamed A2UI: createSurface / updateDataModel" --> Host
  subgraph Agents["Four agents (own processes or containers)"]
    Orch["orchestrator :10100<br/>ownership guard, routing, audit, disposition"]
    Scr["screening_agent :10101<br/>fuzzy watchlist match, adjudication"]
    Kyc["kyc_agent :10102<br/>expected vs actual activity"]
    Adv["adverse_media_agent :10103<br/>article match, relevance marks"]
  end
  Orch -- "A2A SendMessage<br/>allowlisted card URLs only" --> Scr
  Orch -- "A2A" --> Kyc
  Orch -- "A2A" --> Adv
  DB[("SQLite aml.db<br/>cases, audit, dispositions,<br/>adjudications, marks, flags")]
  Orch --- DB
  Scr --- DB
  Kyc --- DB
  Adv --- DB
```

The catalog is the security boundary. Agents send JSON that names components; the host renders
only components from the catalogs it registered, and drops anything else (reported back as
`UNKNOWN_COMPONENT_TYPE`). Before that, the orchestrator drops any agent message that writes to a
surface another agent owns or uses a component outside that agent's catalogs (audited
`rejected_ui`). Only the orchestrator may use `CounterpartyNetwork`.

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser host
  participant O as orchestrator
  participant S as screening_agent
  participant K as kyc_agent
  participant A as adverse_media_agent
  B->>O: SendStreamingMessage "open CASE-003"
  Note over B: one skeleton per expected panel
  par fan-out, each call with its own timeout
    O->>S: SendMessage "open CASE-003"
    S-->>O: createSurface screening-CASE-003
    O-->>B: stream: screening panel
  and
    O->>K: SendMessage "open CASE-003"
    K-->>O: createSurface kyc-CASE-003
    O-->>B: stream: kyc panel
  and
    O-xA: SendMessage (agent down or past the timeout)
    O-->>B: stream: error card orchestrator-error-adverse_media-CASE-003
  end
  B->>O: action retry_agent (adverse_media)
  O->>A: SendMessage "open CASE-003"
  A-->>O: createSurface adverse_media-CASE-003
  O-->>B: deleteSurface error card + the panel
  B->>O: action adjudicate_hit on screening-CASE-002
  Note over O: validate payload, owner of the surface = screening, write audit row
  O->>S: forward the action over A2A
  S-->>O: updateDataModel screening-CASE-002
  O-->>B: relayed update + refreshed disposition gate
```

## Known limits

- Surface ownership lives in the orchestrator's memory. After an orchestrator restart, reopen the
  case (reload the page) before acting on it: actions on surfaces it no longer knows are refused.
- The live LLM path (`LLM_MODE=live`, which writes the case summary and adverse-media summaries) is
  not exercised by any test; everything above runs in mock mode.
- Under `uvicorn --factory main:create`, pass the port as `PORT` too: `--port` alone moves the
  server but not the card URLs or the allowlist, which are built from `PORT`.
- A disposition is final, Request more info included: the case cannot be re-decided later.
- LLM calls that time out keep running in their worker thread (only the wait is bounded).
- The AML database seeds itself lazily (check, then insert). A fresh shared `aml.db` is safe because
  the orchestrator seeds it on the first `open`, before it calls any specialist; seeding it from two
  processes at the same moment could collide.
- In compose, live-mode variables (`LLM_MODEL`, `OPENAI_API_*`, `GEMINI_API_KEY`) are passed through
  only when set in your shell.
- No authentication: a fixed `demo.investigator` user, and CORS allows `http://localhost:*` only.
