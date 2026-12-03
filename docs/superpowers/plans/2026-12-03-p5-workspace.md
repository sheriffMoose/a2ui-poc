# Multi-Agent AML Workspace (prompt-5) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Four A2A services (orchestrator + screening, KYC, adverse media) render their own A2UI v1.0 panels into one React investigator workspace, with a custom `CounterpartyNetwork` catalog component, per-agent routing, resilience and audit.

**Architecture:** see `docs/prompt-5-DECISIONS.md` (binding). Python package `backend/aml/` in the existing uv project; React Workspace view in the existing `frontend/` reusing the HeroUI catalog (`frontend/src/catalog/`, from the `heroui` branch).

**Spec:** `docs/prompt-5-multi-agent-workspace.md` + `docs/prompt-5-DECISIONS.md` (DECISIONS wins).

## Global Constraints

- A2UI `"version": "1.0"`; basic catalog `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json`; AML catalog `https://a2ui-poc.local/catalogs/aml/v1/catalog.json` (orchestrator only).
- A2A via a2a-sdk 1.4.0 (server: `create_agent_card_routes` + `create_jsonrpc_routes`, as `backend/sar/server.py` does; client: `create_client`). A2UI extension `https://a2ui.org/a2a-extension/a2ui/v1.0`; DataPart `metadata.mimeType="application/a2ui+json"`, `data` = array of messages; capabilities key `a2uiRendererCapabilities` forwarded every turn.
- Ports: orchestrator 10100, screening 10101, kyc 10102, adverse_media 10103 (env `PORT` overrides); allowlist from env `AGENT_CARDS` (JSON `{name: card_url}`), default localhost ports.
- Surface IDs `<agent>-<case>`; agent names exactly `orchestrator`, `screening`, `kyc`, `adverse_media`.
- `LLM_MODE=mock` default (deterministic canned text); live = ADK `LlmAgent` + `LiteLlm(model=os.environ["LLM_MODEL"])`.
- Synthetic data only; UI banner `SYNTHETIC DATA – POC`; user `demo.investigator`.
- UI built deterministically in Python with `a2ui.builder.v1_0`; every outbound message passes `validate_payload` against the sender's allowed catalogs.
- No raw HTML: host keeps prompt-4's `renderPlainMarkdown`.
- Prompt-4 (`backend/sar`, `frontend` SAR view, its tests) must keep passing.
- Ruff/prettier. Commits `p5 sliceN - <what>` ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Shared interfaces (created in Task 1, used by all)

- `backend/aml/common/db.py`: `connect(path: str | None = None) -> sqlite3.Connection` (env `AML_DB`, default `backend/data/aml.db`, seeds from `backend/data/seed/aml/` if empty, `check_same_thread=False`); seed tables `cases(case_id, subject_id, title, expected_disposition)`, `customers(customer_id, name, dob, nationality, address, occupation, risk_rating, kyc_refresh_date, expected_monthly_volume)`, `counterparties(counterparty_id, case_id, name, type, country)`, `transactions(txn_id, case_id, counterparty_id, date, amount, currency, direction)`, `watchlist(entry_id, name, aliases JSON, dob, nationality, list_name)`; news in `backend/data/seed/aml/news/*.json` (`{article_id, title, source, date, body, entities: [names]}`).
- `backend/aml/common/a2ui.py`: `a2ui_part(messages: list[dict]) -> Part`, `messages_from(response/parts) -> list[dict]` (accepts array or single-object DataParts), `update(surface_id, path, value) -> dict`, `validate(messages, catalogs) -> list[dict]` (drops + logs invalid).
- `backend/aml/common/service.py`: `serve(name: str, port: int, skills: list, handler)` builds the agent card (A2UI extension params `supportedCatalogIds`) + JSON-RPC app + uvicorn; `handler(text: str | None, action: dict | None, capabilities: dict) -> list[dict]` (async). Text protocol orchestrator→specialist: `open <case_id>`, `status <case_id>` (screening only, returns a text JSON `{"unadjudicated": n}` part instead of A2UI).
- `backend/aml/common/llm.py`: `write(prompt_key: str, context: dict) -> str` (mock: canned per key+case; live: one ADK LlmAgent call).
- `backend/aml/orchestrator/client.py`: `ALLOWLIST: dict[str, str]`; `async call_agent(name, *, text=None, action=None, capabilities, timeout) -> list[dict]` (raises `NotAllowed` for names/URLs off the allowlist, `asyncio.TimeoutError` on timeout).
- `backend/aml/orchestrator/guard.py`: `Ownership` with `accept(agent: str, messages: list[dict], allowed_catalogs) -> tuple[list[dict], list[dict]]` (accepted, rejected) and `owner(surface_id) -> str | None`.
- `backend/aml/orchestrator/audit.py`: `log(conn, *, case_id, owning_agent, action, payload, reason=None, user="demo.investigator")`, `rows(conn, case_id)`.
- Frontend: `frontend/src/workspace/` — `WorkspaceView.tsx` (case tabs, panel grid with a skeleton per expected panel keyed by surface-ID prefix), `a2a.ts` streaming client to the orchestrator; `MessageProcessor([heroCatalog, amlCatalog])` (until Task 4 adds `amlCatalog`, just `heroCatalog`).

## Review Focus

1. A specialist sends `updateDataModel` for another agent's surface → dropped, audited `rejected_ui`, other panels unaffected (Task 5 rogue test; guard unit tests in Task 1).
2. A specialist hangs past the timeout → only its panel becomes an error card; the others render (Task 3).
3. Retry when the agent is still down → error card stays, no duplicate surfaces (Task 3).
4. An action whose `surfaceId` has no recorded owner, or names an off-allowlist agent → rejected and audited, never forwarded (Task 2).
5. Disposition submitted (forged) while hits are unadjudicated → refused server-side (Task 5).

---

### Task 1 (Slice 1): foundation + orchestrator + kyc_agent, KYC panel end to end
Files: `backend/aml/{__init__,common/*,orchestrator/*,kyc/*}.py`, `backend/data/seed/aml/*`, `backend/tests/aml/*`, `backend/pyproject.toml` (rapidfuzz pin for later is fine), `frontend/src/workspace/*`, `frontend/src/App.tsx` (view switch SAR review ↔ Workspace).
- Seed all 3 cases now (all tables + news), shaped for the prompt's scenarios: case 1 clean (common-name screening false positive, no media), case 2 sanctions-adjacent (one counterparty fuzzy-matches a watchlist entity, 2 relevant articles), case 3 mixed (actual activity ≫ expected, irrelevant media hits).
- KYC agent: tools compute expected vs actual in Python (`expected_vs_actual(case_id) -> {expected_monthly, actual_monthly_avg, ratio, flag}`); panel: identity, occupation, expected vs actual, risk rating, KYC refresh date, "Flag KYC refresh needed" button (action handled by kyc, returns an `updateDataModel` marking it flagged).
- Orchestrator: `open <case>` → case summary surface (`orchestrator-summary-<case>`, LLM text via `llm.write`) + relays kyc's surface after the guard; actions route by owner. Audit every action.
- Tests: expected-vs-actual calc; allowlist (`call_agent` refuses unknown name and a card whose interface URL has another origin); guard (prefix mismatch, other owner, unknown component → rejected); audit writes; action payload validation; an in-process A2A round trip orchestrator→kyc (start kyc app with httpx ASGI transport or a real port).
- Frontend: Workspace view renders summary + KYC panel via the HeroUI catalog; Flag button round-trips. **If the `heroui` branch is not merged yet, build against the stock `basicCatalog` and leave a one-line TODO where `heroCatalog` goes** (the merge task swaps it).
- Verify: pytest (prompt-4 + new), vitest, one manual Playwright screenshot. Commit `p5 slice1 - orchestrator and kyc over A2A`.

### Task 2 (Slice 2): screening_agent + adjudication + audit export  — parallel with Task 3
Files: `backend/aml/screening/*`, `backend/tests/aml/test_screening.py`, small orchestrator wiring (allowlist entry, fan-out list), `GET /audit/{case_id}` on the orchestrator, frontend Export audit button.
- rapidfuzz `token_sort_ratio` over name + aliases, with DOB/nationality as differing-field checks; thresholds: ≥ 90 hit, 80–89 possible hit (both shown), < 80 none. Tests pin case 1 (common name → hit that should be adjudicated False), case 2 (counterparty hit), case 3 (none).
- Panel: per hit, customer vs list entity side by side, score, differing fields highlighted (caption "differs"), True match / False match / Needs info each with a required reason (modal per the HeroUI Modal contract, or inline reason field + buttons if HeroUI isn't merged). Adjudication stored by screening (own table `adjudications`); `status <case>` returns unadjudicated count.
- Routing test: an adjudication action for `screening-CASE-002` is forwarded to screening only and audited with `owning_agent="screening"`.

### Task 3 (Slice 3): adverse_media_agent + parallel fan-out + skeletons + timeout/error/Retry — parallel with Task 2
Files: `backend/aml/adverse_media/*`, `backend/tests/aml/test_media.py`, `backend/aml/orchestrator/*` (fan-out with `asyncio.gather` + `wait_for`, error card surface, Retry action), frontend skeletons + streaming.
- Search: match article `entities` against the case subject + counterparties (rapidfuzz ≥ 85), relevance score; LLM summary via `llm.write`; per-article Relevant / Not relevant buttons (handled by adverse_media, stored in its own table).
- Orchestrator streams each specialist's result as it completes (`SendStreamingMessage` to the browser); error card `orchestrator-error-<agent>-<case>` with Retry → re-call that agent; on success `deleteSurface` the error card.
- Tests: fan-out completes with one agent raising/timing out (others delivered, error card produced); Retry success path; relevance scoring for cases 2 and 3.
- Coordination with Task 2: both edit the orchestrator's specialist list and allowlist — keep edits to the single `SPECIALISTS` list / `ALLOWLIST` dict lines; the merge resolves trivially.

### Task 4 (Slice 4): CounterpartyNetwork custom component + drill-down
Files: `backend/aml/catalog/aml_catalog.json`, `backend/aml/catalog/builder.py` (Pydantic builder for the one component, `@catalogId` set), orchestrator network surface + `get_counterparties(case_id)` tool, `frontend/src/workspace/aml-catalog.tsx` (zod schema + Cytoscape impl, `new Catalog(AML_ID,'1.0',[impl])`), tests.
- Nodes coloured by risk; counterparties that hit screening are red (orchestrator asks screening for hit names via `status`, extend its JSON with `hit_names`); edge width by total amount. Node click → action `open_counterparty` (context nodeId) → orchestrator replies with an `updateDataModel` filling a transactions table (basic List/Row/Text) in the same surface.
- Tests: catalog JSON loads via `Catalog.from_json` and a network surface validates against basic+AML; a specialist's processor (basic only) rejects `CounterpartyNetwork`; Vitest: the component renders from a data-model update (node count), zod prop names == catalog JSON property names.

### Task 5 (Slice 5): disposition, rogue agent, Docker, README, e2e
- Disposition surface (Escalate to SAR / Close – no concern / Request more info, mandatory reason) blocked by `@checks` and server-side until `screening status` reports 0 unadjudicated.
- Rogue test: a fake specialist (test-only app) sends an unknown component and an update to `kyc-<case>`; orchestrator rejects + audits; Vitest: unknown component rejected by the host.
- `docker-compose.yml`: add 4 agent services (same backend image, different command, shared `aml.db` volume, `AGENT_CARDS` with service hostnames) next to prompt-4's services; `make dev-workspace`, `make e2e`.
- README section for prompt-5: setup, ports, demo script (prompt §Demo script), Mermaid architecture + sequence diagrams.
- Playwright e2e (mock mode) of demo steps 1–6 including agent-down: stop the adverse_media process (the e2e starts each agent as its own webServer so it can kill one), open case 3, see the error card, restart, Retry.
