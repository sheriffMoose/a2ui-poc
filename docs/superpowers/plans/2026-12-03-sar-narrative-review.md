# SAR Narrative Review (A2UI v1.0) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An ADK agent drafts a 7-section SAR narrative per synthetic case and renders it as an A2UI v1.0 surface in React, where an investigator approves / edits / regenerates / rejects each section, with every action audited in SQLite.

**Architecture:** `backend/` is a Python A2A server (`a2a-sdk` Starlette + uvicorn) whose custom `AgentExecutor` validates inbound A2UI `action`s, logs them, runs tools / the drafter (ADK `LlmAgent` on `LiteLlm`, or canned mock drafts), validates citations, and replies with A2UI v1.0 messages built deterministically in Python. The surface is created once (`createSurface` with components + dataModel); everything after is `updateDataModel` by JSON Pointer. `frontend/` is Vite + React + `@a2ui/react` with `MessageProcessor`, talking A2A from the browser.

**Tech Stack:** Python 3.13, uv, google-adk 2.15.1, a2ui-agent-sdk 0.13.0, a2ui-core 0.8.0, a2ui-a2a 0.5.0, a2a-sdk[http-server], sqlite3, pytest, ruff · React 19, TypeScript, Vite, @a2ui/react 0.17.0, @a2ui/web_core 0.17.0, @a2a-js/sdk, Vitest + RTL, Playwright, prettier.

**Spec:** `docs/prompt-4-sar-narrative-review.md` + `DECISIONS.md` (DECISIONS wins where they differ).

## Global Constraints

- Every A2UI message: `"version": "1.0"`; catalog `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json`; basic-catalog components only.
- A2A extension URI `https://a2ui.org/a2a-extension/a2ui/v1.0`; DataPart `metadata.mimeType = "application/a2ui+json"`, `data` is an **array** of messages; client sends `metadata.a2uiRendererCapabilities = {"1.0": {"supportedCatalogIds": [<basic v1>]}}`.
- Exact pins: see DECISIONS.md §1.
- Synthetic data only; UI shows the banner text `SYNTHETIC DATA – POC`.
- `LLM_MODE=mock` (default) is fully offline and deterministic. `LLM_MODEL` → `LiteLlm(model=...)`; no Google Cloud dependency.
- Demo user: `demo.investigator`. Prompt version constant: `PROMPT_VERSION = "sar-v1"`.
- Section keys, in order: `who, what, when, where, why, how, summary`.
- Citation syntax in narrative text: `[TXN-000123]`, `[KYC-S001]`.
- `a2ui-adk` is not used: the UI is not LLM-generated (DECISIONS §5.8).
- Format Python with ruff, TS with prettier. Commits: `sliceN - <what>`.

## Review Focus

1. Clicking Approve twice, or Approve on an already-approved section → idempotent, no second audit row, progress unchanged. (Task 2 test `test_approve_twice_is_idempotent`.)
2. Action for a section of a *different* case than the surface (`caseId` tampered) → rejected, audit row with `action="rejected_payload"`, no state change. (Task 2 test `test_action_case_mismatch_rejected`.)
3. Edit that introduces a new unsupported claim on an approved section → section returns to `draft`, re-validated, approve blocked again. (Task 4 test `test_edit_revalidates_and_unapproves`.)
4. Repeated `createSurface` when the case is reopened (A2A replays) → client ignores the duplicate, no `INTEGRITY_ERROR` crash. (Task 5 test `reopening a case does not recreate the surface`.)
5. Assemble requested via a forged action before all 7 are approved → server refuses. (Task 5 test `test_assemble_requires_all_approved`.)

---

## File Structure

```
a2ui-poc/
  backend/
    pyproject.toml              uv project, pins, ruff, pytest config
    data/seed/cases.json        generated synthetic cases (committed)
    sar/
      seed.py                   make_seed(rng_seed=42) -> dict; `python -m sar.seed` writes cases.json
      store.py                  sqlite3: init_db, case/section state, audit rows
      tools.py                  get_case, list_transactions, get_kyc, summarize_activity, draft_section
      validator.py              citation + amount/date/count checks
      drafter.py                ADK LlmAgent `sar_drafter` (live) + canned mock drafts
      ui.py                     A2UI v1.0 surface + updateDataModel builders
      actions.py                inbound action schema, ownership checks, handlers -> messages
      server.py                 A2A app, AgentExecutor, /audit, /export routes
    tests/                      pytest per module
  frontend/
    package.json, vite.config.ts, index.html
    src/a2a.ts                  sendToAgent(), A2A client + capabilities
    src/App.tsx                 banner, case picker, MessageProcessor, A2uiSurface, export buttons
    src/*.test.tsx              Vitest
    e2e/demo.spec.ts            Playwright demo script (mock mode)
  docker-compose.yml, Makefile, README.md, DECISIONS.md
```

---

### Task 1 (Slice 1): Seed data, `get_case`, case header surface end to end

**Files:** Create `backend/pyproject.toml`, `backend/sar/{seed,store,tools,ui,server}.py`, `backend/data/seed/cases.json`, `backend/tests/{test_seed,test_tools,test_ui}.py`, `frontend/*` (Vite scaffold, `src/a2a.ts`, `src/App.tsx`), `Makefile`, `.gitignore`; `git init` at `a2ui-poc/`.

**Interfaces — Produces:**
- `cases.json` shape: `{"cases": [{"case_id": "CASE-001", "typology": "structuring"|"rapid_movement"|"funnel", "subjects": [{"subject_id": "S001", "name", "occupation", "expected_activity", "kyc_id": "KYC-S001"}], "accounts": [{"account_id": "ACCT-…", "subject_id", "branch"}], "alerts": [{"alert_id": "ALR-…", "rule", "date"}], "transactions": [{"txn_id": "TXN-000001", "date": "YYYY-MM-DD", "amount": float, "currency": "USD", "direction": "in"|"out", "type": "cash_deposit"|"wire"|"transfer", "account_id", "counterparty", "branch"}]}]}`
- `store.init_db(path: str) -> sqlite3.Connection` (creates tables, loads seed if empty; `path=":memory:"` in tests).
- `tools.get_case(case_id: str) -> dict`, `tools.list_transactions(case_id: str, filters: dict | None = None) -> list[dict]` (filters: `type`, `direction`, `min_amount`, `max_amount`, `date_from`, `date_to`), `tools.get_kyc(subject_id: str) -> dict`, `tools.summarize_activity(case_id: str) -> dict` with keys `total_in, total_out, total_suspicious, date_from, date_to, txn_count, counterparties: list[str]`.
- `ui.surface_id(case_id) -> str` = `f"sar-{case_id}"`; `ui.create_surface(case: dict, summary: dict, sections: list[dict]) -> dict` (one `createSurface` message with components + dataModel). Data model root keys: `/case` (subject, typology, alertIds, totalSuspicious, dateRange), `/progress` (`{"approved": int, "total": 7, "label": "N / 7 sections approved"}`), `/sections` (empty list in this task), `/audit` (list).
- `server.app` (Starlette); executor handles a text message `open CASE-001` → replies with `[createSurface]`.
- `frontend/src/a2a.ts`: `sendToAgent(payload: {text?: string; a2ui?: object[]}) -> Promise<object[]>` returns the A2UI messages from the reply's DataParts.

- [ ] **Step 1: Failing tests.**
  - `test_seed.py::test_three_typologies` — 3 cases, typologies `{"structuring","rapid_movement","funnel"}`, each 30–80 txns, txn ids unique and match `^TXN-\d{6}$`.
  - `test_seed.py::test_structuring_under_threshold` — CASE-001 has ≥10 `cash_deposit`s with `9000 <= amount < 10000` across ≥3 branches.
  - `test_seed.py::test_deterministic` — `make_seed(42) == make_seed(42)`.
  - `test_tools.py::test_summarize_activity_totals` — `total_in == sum(in amounts)` computed independently in the test; `date_from/date_to` = min/max date.
  - `test_tools.py::test_list_transactions_filters` — `{"type":"cash_deposit","max_amount":9999.99}` returns only matching rows.
  - `test_tools.py::test_get_case_unknown_raises` — `KeyError`.
  - `test_ui.py::test_create_surface_valid_v1` — message validates with `a2ui.utils.validate_payload` against the v1.0 basic catalog; `version == "1.0"`; root component id `root`; `dataModel.progress.label == "0 / 7 sections approved"`.
- [ ] **Step 2:** `cd backend && uv run pytest` → FAIL (modules missing).
- [ ] **Step 3: Implement.** `seed.py` with `random.Random(rng_seed)`, fake names from a fixed in-file list; write `cases.json` via `uv run python -m sar.seed`. `store.py` plain `sqlite3`, seed rows as JSON blobs per case (no ORM). Header UI: `Card > Column[Text("# {subject}"), Row[Text typology, Text alert ids, Text total, Text date range], Text {"@path":"/progress/label"}]`, built with `a2ui.builder.v1_0`.
- [ ] **Step 4:** `uv run pytest` → PASS. `uv run ruff check . && uv run ruff format --check .` → clean.
- [ ] **Step 5: Wire end to end.** `server.py`: `A2AStarletteApplication` with agent card advertising the A2UI v1.0 extension (`get_a2ui_agent_extension`), CORS for `http://localhost:5173`, port `10002`; executor calls `try_activate_a2ui_extension`, replies with `create_a2ui_part(...)` DataPart. Frontend: `MessageProcessor([basicCatalog], onAction, {version: '1.0', errorHandler})`, three plain React buttons (CASE-001..003) send `open <id>`; banner `SYNTHETIC DATA – POC`; `<A2uiSurface>` for the created surface.
- [ ] **Step 6: Verify.** `make dev` (runs `uv run python -m sar.server` + `npm run dev`); click CASE-001 → header shows subject, typology, alerts, total, date range, `0 / 7 sections approved`. Screenshot via Playwright.
- [ ] **Step 7: Commit** `slice1 - seed data, get_case, case header surface`.

### Task 2 (Slice 2): Who card + Approve + audit log

**Files:** Create `backend/sar/{validator,drafter,actions}.py`, `backend/tests/{test_actions,test_audit}.py`; modify `ui.py`, `store.py`, `server.py`.

**Interfaces — Produces:**
- Section data item (`/sections/N`): `{"key": "who", "title": "Who", "text": str, "draftText": str, "status": "draft"|"approved"|"rejected", "citations": [str], "claims": [{"sentence": str, "supported": bool, "reason": str}], "unsupportedCount": int, "validationLabel": "Supported"|"N unsupported claims", "instruction": "", "reason": "", "selectedEvidence": null}`.
- `drafter.draft(section: str, case: dict, instructions: str | None) -> tuple[str, str]` → `(text, model_name)`; mock returns `("…", "mock")`.
- `store.get_sections(conn, case_id) -> list[dict]`, `store.save_section(conn, case_id, section: dict) -> None`.
- `store.log_action(conn, *, case_id, section, action, before=None, after=None, diff=None, note=None, model=None, prompt_version=None, user="demo.investigator") -> dict` (returns the row incl. ISO `ts`); `store.audit_rows(conn, case_id) -> list[dict]`.
- `actions.Action` (pydantic): `name: Literal["approve","edit_save","regenerate","reject","show_evidence","assemble"]`, `surfaceId: str`, `sourceComponentId: str`, `timestamp: str`, `context: {caseId: str, sectionKey: str | None, text: str | None, instruction: str | None, reason: str | None, evidenceId: str | None}`; `extra="forbid"` on context.
- `actions.handle(conn, raw: dict) -> list[dict]` → A2UI messages (`updateDataModel` only).
- `ui.section_updates(case_id, index: int, section: dict, progress: dict, audit_row: dict) -> list[dict]` → messages for `/sections/{index}`, `/progress`, and `/audit` (append = write `/audit/{len}`).

- [ ] **Step 1: Failing tests.**
  - `test_actions.py::test_approve_updates_section_progress_audit` — approve `who` on CASE-001 → messages touch exactly paths `/sections/0/status`… (or `/sections/0`), `/progress`, `/audit/0`; no `createSurface` / `updateComponents`; progress label `1 / 7 sections approved`.
  - `test_actions.py::test_approve_twice_is_idempotent` — second approve: no new audit row, progress still 1.
  - `test_actions.py::test_action_case_mismatch_rejected` — `surfaceId="sar-CASE-001"`, `context.caseId="CASE-002"` → no state change; audit row `action == "rejected_payload"`.
  - `test_actions.py::test_unknown_field_rejected` / `test_unknown_section_rejected` / `test_bad_action_name_rejected`.
  - `test_audit.py::test_log_action_fields` — row has `ts, user, case_id, section, action, before, after, diff, note, model, prompt_version`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.** Section card template (`Card > Column[Text title, Text {"@path":"text"}, Text {"@path":"validationLabel"} caption, Text {"@path":"status"} caption, Row[Button Approve]]`) inside `List.children = {"componentId": "section_card", "path": "/sections"}`; Approve context `{caseId, sectionKey: {"@path":"key"}}`. Audit panel = `List` templated over `/audit` with `Text formatString("${ts} ${user} ${action} ${section}")`. Opening a case drafts `who` only (this slice). Validator stub returns all-supported (real in Task 3).
- [ ] **Step 4:** run → PASS; ruff clean.
- [ ] **Step 5: Verify in browser.** Open CASE-001, click Approve on Who → progress `1 / 7`, audit panel shows one row, header untouched.
- [ ] **Step 6: Commit** `slice2 - Who card, approve, audit log`.

### Task 3 (Slice 3): All 7 sections, evidence chips, validator

**Files:** modify `validator.py`, `drafter.py`, `ui.py`, `actions.py`; create `backend/tests/test_validator.py`, `backend/sar/mock_drafts.py`.

**Interfaces — Produces:**
- `validator.validate(text: str, case: dict) -> list[dict]` (claims as in Task 2 shape). Rules, per sentence:
  - IDs = regex `\[(TXN-\d{6}|KYC-S\d{3})\]`. A cited ID that is not in the case → unsupported, reason `"unknown id TXN-…"`.
  - A sentence containing an amount (`\$[\d,]+(\.\d{2})?`), a date (`\d{4}-\d{2}-\d{2}`) or a count (`\b(\d+) (deposits|transfers|wires|transactions)\b`) with no cited ID → unsupported, `"no citation"`.
  - Amount must equal one cited txn's amount or the sum of cited txns (±0.01) → else `"amount mismatch"`.
  - Date must be one of the cited txns' dates, or a range endpoint equal to min/max of cited dates → else `"date mismatch"`.
  - Count must equal the number of cited TXN ids → else `"count mismatch"`.
  - Sentences with no figures and no IDs are supported (narrative glue).
- `mock_drafts.MOCK[case_id][section] -> str` and `mock_drafts.REGENERATED[case_id][section] -> str` (used when instruction is given). CASE-001 `what` draft contains exactly one wrong-amount claim; its regenerated version is fully supported.
- Evidence chips: in the card, `Row` templated over `citations` (`componentId "evidence_chip"`, path `citations` relative); chip = borderless `Button(Text {"@path": ""}?)` — use the item value; action `show_evidence` with `evidenceId`. Handler sets `/sections/N/selectedEvidence` to the txn/KYC record; a `Modal` in the card shows it.
- Approve button `@checks`: `unsupportedCount == 0`; server also refuses approve when `unsupportedCount > 0` (audit `approve_blocked`).

- [ ] **Step 1: Failing tests** (`test_validator.py`): `test_supported_claim`, `test_unsupported_no_citation`, `test_wrong_amount`, `test_missing_id`, `test_wrong_count`, `test_wrong_date`, `test_sum_of_cited_amounts_ok`, `test_all_mock_drafts_supported_except_case1_what` (iterates MOCK). Plus `test_actions.py::test_approve_blocked_when_unsupported` and `test_show_evidence_sets_selected`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.** Opening a case drafts all 7 (mock: instant; live: sequential `drafter.draft`). Live drafter: ADK `LlmAgent(name="sar_drafter", model=LiteLlm(model=os.environ["LLM_MODEL"]), tools=[get_case, list_transactions, get_kyc, summarize_activity], instruction=<cite every figure as [TXN-…]/[KYC-…]>)` run via `InMemoryRunner`; `tools.draft_section(section, case_id, instructions=None)` calls `drafter.draft`, then `validator.validate`.
- [ ] **Step 4:** run → PASS; ruff clean.
- [ ] **Step 5: Verify in browser:** CASE-001 shows 7 cards; `What` shows `1 unsupported claims` and its Approve is disabled; clicking a chip opens the txn details.
- [ ] **Step 6: Commit** `slice3 - all sections, evidence chips, validator`.

### Task 4 (Slice 4): Edit / Regenerate / Reject with incremental updates

**Files:** modify `actions.py`, `ui.py`, `store.py`; tests in `test_actions.py`.

**Interfaces — Consumes:** Task 2/3 shapes. **Produces:** handlers:
- `edit_save` (context `text` from `{"@path":"draftText"}`) → re-validate, `status="draft"`, audit with `before`, `after`, `diff` (`difflib.unified_diff`, joined string).
- `regenerate` (context `instruction`) → `drafter.draft(..., instructions)`, re-validate, `status="draft"`, audit `note=instruction`, `model`, `prompt_version`.
- `reject` (context `reason`, required non-empty) → `status="rejected"`, audit `note=reason`.
- All three emit only `updateDataModel` for `/sections/{i}`, `/progress`, `/audit/{n}`.
- UI per card: `TextField(label="Edit", value={"@path":"draftText"}, variant="longText")` + Save button; `TextField(label="Instruction", value={"@path":"instruction"})` + Regenerate; `TextField(label="Reason", value={"@path":"reason"})` + Reject.

- [ ] **Step 1: Failing tests:** `test_edit_saves_diff`, `test_edit_revalidates_and_unapproves`, `test_regenerate_case1_what_becomes_supported` (instruction `"only use cited deposits"` → `unsupportedCount == 0`, audit has `model == "mock"`, `prompt_version == "sar-v1"`), `test_reject_requires_reason`, `test_updates_touch_only_that_section` (paths ⊆ {`/sections/i…`, `/progress`, `/audit/n`}).
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** run → PASS; ruff clean.
- [ ] **Step 5: Verify in browser:** demo steps 2–4 work; audit panel shows the edit diff.
- [ ] **Step 6: Commit** `slice4 - edit, regenerate, reject flows`.

### Task 5 (Slice 5): Assemble + export, audit export, frontend tests, e2e, Docker, README

**Files:** modify `actions.py`, `ui.py`, `server.py`, `App.tsx`; create `frontend/src/{guardrails,approve}.test.tsx`, `frontend/e2e/demo.spec.ts`, `frontend/playwright.config.ts`, `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `README.md`.

**Interfaces — Produces:**
- `assemble` action → server refuses unless all 7 approved (audit `assemble_blocked`); else sets `/assembled = {"markdown": str}` and the surface shows a preview Card (`Text {"@path":"/assembled/markdown"}`). Assemble button `@checks` on `/progress/approved == 7`.
- `GET /audit/{case_id}` → JSON list (`store.audit_rows`). `GET /export/{case_id}?format=md|json` → narrative (404 / 409 if not assembled). Frontend "Export narrative (MD)", "Export narrative (JSON)", "Export audit trail" are plain links/downloads.
- Server-side: browser `error` messages (sent via `errorHandler`) are logged with `logging.warning` and audited as `renderer_error`.

- [ ] **Step 1: Failing tests.**
  - pytest `test_assemble_requires_all_approved`, `test_assemble_markdown_has_7_headings`, `test_audit_endpoint_returns_rows` (Starlette `TestClient`), `test_export_json_shape`.
  - Vitest `guardrails.test.tsx::rejects unknown component type` — feed `createSurface` with `{"id":"x","component":"ScriptTag"}` → nothing for it in the DOM, `errorHandler` called with code `UNKNOWN_COMPONENT_TYPE`, `console.error` (spy) called.
  - Vitest `approve.test.tsx::approve updates progress` — feed surface, click Approve, assert the `actionHandler` got `{name:"approve", context:{sectionKey:"who"}}`; feed the backend's recorded reply (fixture JSON generated by a pytest helper) → text `1 / 7 sections approved`.
  - Vitest `reopening a case does not recreate the surface` — second identical `createSurface` is skipped, no error.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** `uv run pytest`, `npm test` → PASS; ruff + prettier clean.
- [ ] **Step 5: e2e.** `e2e/demo.spec.ts` follows the README demo script steps 1–5 with `LLM_MODE=mock` (Playwright `webServer` starts both). Run `npx playwright test --trace off` → PASS.
- [ ] **Step 6: Docker + README.** Compose: `backend` (uv image, port 10002), `frontend` (node build + `vite preview`, port 5173). README: setup, `make dev`, `docker compose up`, demo script (prompt §Demo script verbatim), Mermaid architecture diagram, env vars. Docker can't be verified on the study machine — README says so; verify on the MacBook.
- [ ] **Step 7: Commit** `slice5 - assemble, exports, tests, docker, readme`.

---

## Self-review notes

- Spec coverage: header (T1), cards/actions (T2–4), evidence chips + validator (T3), assemble/export (T5), audit log + endpoint + export (T2, T5), guardrail test (T5), payload validation (T2), mock mode (T3), LiteLlm (T3), docker/make/README (T1, T5), e2e (T5). `get_kyc`, `list_transactions` tested in T1.
- Deviation logged in DECISIONS: folders, `a2ui-adk` unused, executor calls `draft_section` directly (deterministic orchestration) and the ADK agent runs inside it in live mode.
