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

Without `make` (Windows), run the two halves in two terminals:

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

With Docker:

```bash
docker compose up --build   # backend (main.py) :8000, frontend (vite preview) :5180
```

## Tests

```bash
make test   # backend pytest + frontend Vitest
make e2e    # Playwright: the demo script below, steps 1-5, in mock mode
```

`make e2e` starts its own backend (`main.py` on port 10015, `LLM_MODE=mock`, fresh temporary DBs) and
Vite (port 5184), so it never touches a running dev server or `backend/sar.db`. Without `make`:
`cd frontend && npx playwright test --trace off`.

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
- Docker was not verified on the Windows study machine (no Docker there). Verify `docker compose up`
  on the MacBook.
