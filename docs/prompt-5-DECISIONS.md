# Prompt-5 DECISIONS — Multi-agent AML investigator workspace

Researched 2026-12-03 against github.com/google/A2UI @ `9c3b32b`, the A2A spec 1.0.0 (a2a-protocol.org), a2a-sdk 1.4.0 and google-adk 2.15.1 installed packages, and live PyPI/npm. Prompt-4's `DECISIONS.md` (root) still applies to the shared pieces; this file covers prompt-5.

## 1. Pinned versions

| What | Pin | Note |
|---|---|---|
| A2UI spec | v1.0 (`"version": "1.0"`) | current per `specification/versions.json` |
| A2A spec | 1.0.0 | JSON-RPC methods `SendMessage` / `SendStreamingMessage`; card at `/.well-known/agent-card.json` with `supportedInterfaces[]`; header `A2A-Extensions` |
| `a2a-sdk[http-server]` | 1.4.0 | protobuf types (`a2a.types`), `create_client`, `create_agent_card_routes`, `create_jsonrpc_routes` |
| `google-adk` | 2.15.1 | `LlmAgent` + `LiteLlm` for the LLM-written text |
| `a2ui-agent-sdk` / `a2ui-core` | 0.13.0 / 0.8.0 | v1.0 builders, `A2uiGenerator`, `CatalogConfig`, `validate_payload` |
| `a2ui-a2a` | 0.5.0 | extension helpers, `renderer_capabilities_from_message` |
| `a2ui-adk` | 0.4.0 | pinned per the prompt; **not used** (see §6.3) |
| `rapidfuzz` | 3.14.7 | screening fuzzy match |
| `litellm` | per google-adk's range (`>=1.84,<1.106.3`) | |
| `@a2ui/react` / `@a2ui/web_core` | 0.17.0 / 0.17.0 | |
| `@a2a-js/sdk` | 1.3.0 | browser → orchestrator |
| `cytoscape` | 3.35.0 | the one graph dependency |
| HeroUI stack | as the prompt-4 makeover (`@heroui/react` 3.2.6, Tailwind 4.3.3, offline Material Symbols) | shared `frontend/src/catalog/` |

## 2. Services and ports

| Service | Module | Port | Owns surfaces |
|---|---|---|---|
| `orchestrator` | `backend/app/aml/orchestrator` | 10100 | `orchestrator-summary-<case>`, `orchestrator-network-<case>`, `orchestrator-disposition-<case>`, error cards `orchestrator-error-<agent>-<case>` |
| `screening_agent` | `backend/app/aml/screening` | 10101 | `screening-<case>` |
| `kyc_agent` | `backend/app/aml/kyc` | 10102 | `kyc-<case>` |
| `adverse_media_agent` | `backend/app/aml/adverse_media` | 10103 | `adverse_media-<case>` |
| web | `frontend/` (same Vite app as prompt-4, new "Workspace" view) | 5180 | — |

One uv project (`backend/pyproject.toml`), four entry points (`python -m app.aml.<service>`), one Docker image run four ways. Each service is a FastAPI app (`app.common.service.create_app`) in its own process. Prompt-4 (`app.sar`, port 10002) shares `app.common`.

**Single-process dev mode (added 2026-12-03).** `backend/main.py` mounts every agent's FastAPI app on one port (8000): `/sar`, `/aml/orchestrator`, `/aml/screening`, `/aml/kyc`, `/aml/adverse_media`. Each card's interface URL carries the prefix (`build(..., base_url=...)`), CORS is set once on the top-level app, and the orchestrator still calls the specialists over A2A HTTP on the same server (allowlist defaults to the prefixed card URLs). Standalone processes (`python -m app.sar`, `python -m app.aml.<service>`) stay for compose and the agent-down demo, which single-process mode cannot show.

**Compose (added 2026-12-03, slice 5b).** One container per agent from the same image (`python -m app.aml.<agent>`). A specialist's card advertises `PUBLIC_URL` (e.g. `http://kyc_agent:10102/`, read by `service.build` when no `base_url` is passed), and the orchestrator's `AGENT_CARDS` lists the same hostnames, so the same-origin check passes. Only the orchestrator (10100) and `sar` (10002) are published; the frontend is built with those localhost URLs.

## 3. Message types

- Agent → host: `createSurface` (components + `dataModel` in one message), `updateDataModel` (incremental), `deleteSurface` (not needed). DataPart `metadata.mimeType = "application/a2ui+json"`, `data` = array of messages (spec). The host also accepts a single object per part (what `a2ui-a2a`'s `create_a2ui_part` and the Lit sample emit).
- Host → agent: `action` (`name`, `surfaceId`, `sourceComponentId`, `timestamp`, `context`) and `error`.
- Renderer capabilities ride every turn in `message.metadata["a2uiRendererCapabilities"] = {"1.0": {"supportedCatalogIds": [BASIC, AML]}}`; a turn without them gets no A2UI (spec). The orchestrator forwards the same capabilities to each specialist on every call.
- The data model, when sent, uses the v1.0 key `a2uiRendererDataModel` (not the v0.9 `a2uiClientDataModel` some SDK paths still read).

## 4. Catalog and negotiation

- **AML catalog**: `catalogId` = `https://a2ui-poc.local/catalogs/aml/v1/catalog.json` (URI-shaped, need not resolve; `$id` the same). One component, `CounterpartyNetwork`: `nodes` and `edges` as `DynamicValue` (bound to `/network/nodes`, `/network/edges`), `onNodeClick` as `Action`. Node shape `{id, label, type, riskLevel}` and edge shape `{source, target, totalAmount, txnCount}` documented in the catalog's property descriptions/`instructions`.
- **Mixable catalogs** (v1.0's extension mechanism; there is no inheritance): surfaces keep the basic catalog as `createSurface.catalogId`; the `CounterpartyNetwork` component carries `"@catalogId": "<AML id>"`.
- **Who may use it**: only the orchestrator registers `CatalogConfig(BasicCatalog("1.0"))` + the AML catalog in its `A2uiGenerator`; specialists register basic only. `create_processor(capabilities)` intersects with the renderer's `supportedCatalogIds`, so a specialist never gets the AML catalog in its prompt/validator even though the host advertises it — "agents that don't know the component never send it".
- **Cards**: each agent card's A2UI extension `params.supportedCatalogIds` lists what that agent uses (orchestrator: basic + AML; specialists: basic).
- **Codegen**: the prompt asks for `a2ui_cli` if the docs recommend it. The CLI is Dart (`dart/a2ui_cli`, `a2ui codegen` emits Python builders only; `a2ui lint`). Dart isn't on the study machine; for one component a hand-written Pydantic builder is smaller. Docs win on the catalog format; we validate the catalog JSON with `Catalog.from_json` + `validate_payload` in a test instead of `a2ui lint`.
- **Host**: `MessageProcessor([heroCatalog, amlCatalog])` — the shared HeroUI implementation of basic + a Cytoscape `CounterpartyNetwork` registered as `new Catalog(AML_ID, '1.0', [impl])`. The zod schema is kept in sync with the catalog JSON by hand (no TS codegen exists); a test checks the prop names match.

## 5. Orchestration (A2A)

- The orchestrator calls specialists with the **raw a2a-sdk client** (`create_client` + `ClientConfig(streaming=…)`), fan-out with `asyncio.gather(..., return_exceptions=True)` and a per-call `asyncio.wait_for` timeout (default 5 s, env `SPECIALIST_TIMEOUT_S`). Not ADK `RemoteA2aAgent`: it has one global timeout, no per-branch failure handling, and re-encodes parts through ADK converters. The orchestrator is still an ADK service (its LLM writes the case-summary prose in live mode).
- **Allowlist**: a static dict `{agent name: agent-card URL}` from env (defaults to localhost ports / compose service names). The client only fetches those card URLs, refuses redirects, and checks every `supportedInterfaces[].url` in the fetched card has the same origin as the allowlisted card URL before sending. Any other URL → refused + audited. (Card signing exists in spec §8.4 but is out of scope for the POC; noted.)
- **Streaming to the browser**: the browser calls the orchestrator with `SendStreamingMessage`; the orchestrator emits each specialist's A2UI as soon as that call completes, so panels stream in independently. The host shows a HeroUI skeleton per expected panel until its first `createSurface` arrives.
- **Failure**: a timeout/exception for one specialist produces an orchestrator-owned error card surface (`orchestrator-error-<agent>-<case>`) with a **Retry** button; Retry is an orchestrator action that re-calls only that specialist and, on success, deletes the error surface.

## 6. Surface ownership and action routing

1. **Ownership rule**: surface IDs are `<agent>-<...>`. The orchestrator records `owner[surfaceId] = agent` on the first `createSurface` it relays, and **drops** (and audits as `rejected_ui`) any message from an agent whose `surfaceId` is not prefixed with that agent's name or is owned by another agent, and any component type outside that agent's active catalogs (validated with `validate_payload` against the agent's allowed catalogs before relaying). This is the rogue-agent guardrail; the host's own catalog check (unknown component → dropped + `UNKNOWN_COMPONENT_TYPE` reported) is the second line.
2. **Routing**: every browser action goes to the orchestrator (one endpoint). It validates the payload (pydantic schema per action name, case ownership), looks up `owner[action.surfaceId]`, audits it, and forwards it over A2A to that agent with the capabilities; the reply is relayed back. Orchestrator-owned actions (Retry, node click, disposition) are handled locally.
3. **Why not `A2uiSubagentMap`** (a2ui-adk 0.4.0): it only reads single-object DataParts (array parts are silently ignored → no ownership, no routing), strips the v0.9 data-model key, and checks only `createSurface`/`deleteSurface`, not updates from non-owners. Our ~40-line map does the three things we need.

## 7. Data, audit, disposition

- SQLite file (`backend/data/aml.db`, env `AML_DB`) seeded from `backend/data/seed/aml/*.json` (cases, customers, accounts, transactions, watchlist, KYC) plus `backend/data/seed/aml/news/*.json` (fake articles). Specialists read case data through their tools. In Docker the DB is one shared volume (`aml-data`, `AML_DB=/data/aml.db`), **writable by every agent**: amended 2026-12-03 from "read-only for specialists", since a controller ruling put the specialists' own state tables (screening `adjudications`, adverse media `media_marks`, KYC `kyc_flags`) in the shared DB. Each agent still writes only its own tables; the audit stays orchestrator-only.
- **Audit** (`audit` table, written only by the orchestrator, since every action passes through it): `ts, user, case_id, owning_agent, action, payload (JSON), reason`. `GET /audit/{case_id}` + "Export audit trail" (JSON).
- **Disposition** (orchestrator surface `orchestrator-disposition-<case>`): three buttons Escalate to SAR / Close – no concern / Request more info (each submits; action `disposition`, decision `escalate_to_sar | close_no_concern | request_more_info`), a mandatory Markdown reason (`richText` field; HTML tags `<[a-zA-Z/!]` are refused by a client `@checks` `not(regex(...))` and by the server with the same rule as the SAR notes, `app.common.a2ui.HTML_TAG`; a plain `<` is fine). Gate (ruling R4) from screening's `status` over A2A (`{unadjudicated, needs_info, hit_names}`, not its tables): Escalate and Close need `unadjudicated == 0` and `needs_info == 0`, Request more info needs `unadjudicated == 0`; screening unavailable or a malformed reply blocks all three. The surface's `/gate/{clearOk, infoOk, status}` drives each button's `@checks` (`quietChecks`: the failed check is a tooltip); the orchestrator re-queries status after every adjudication it forwards and pushes `/gate`. The server re-checks on submit: a refused submit (gate, or the case already disposed) is audited `disposition_blocked` with why and answered with the current gate (and the stored decision, if any), so the page never fails silently. The row is saved before the `disposition` audit row; a concurrent second insert (`IntegrityError`) becomes `disposition_blocked` ("already decided"). Accepted: one row per case in the orchestrator's `dispositions` table (`case_id` primary key, `decision, reason, ts, user`), audited `disposition` with the reason in the audit `reason` column; the surface then hides the inputs (`showIf: "/open"`) and shows the decision as a badge with its reason, read-only (also on reopen).
- **Screening decisions** in the panel: once a hit is adjudicated its reason field and buttons hide (`showIf: "/hits/<i>/open"`) and the decision shows as a badge (`True match` danger, `False match` success, `Needs info` warning) with the reason. The server still accepts a re-adjudication; the UI doesn't offer it.

## 8. Where this differs from the prompt (docs or Mostafa win)

1. **Folders**: `backend/` and `frontend/` instead of `agents/*` and `web/` (Mostafa). Agents are `backend/app/aml/{orchestrator,screening,kyc,adverse_media}` (moved from `backend/aml/` by the restructure); seed data `backend/data/seed/aml/`.
2. **Frontend**: the prompt-4 React app gains a Workspace view and reuses the HeroUI basic-catalog implementation (Mostafa).
3. **`a2ui-adk`**: pinned, not used (§6.3). The prompt lists it in the stack.
4. **`a2ui_cli`**: Dart-only Python codegen; not used for one component (§4).
5. **A2A naming**: spec 1.0 renamed methods (`SendMessage`) and the header (`A2A-Extensions`); prompt-era names (`message/send`, `X-A2A-Extensions`) are v0.3.
6. **"Write to another agent's surface"** is not prevented by any SDK; the orchestrator enforces it (§6.1).
7. **Deterministic UI**: like prompt-4, agents build their A2UI in Python; the LLM writes only text (adverse-media summaries, the case summary). Mock mode returns canned text.
