# DECISIONS

Researched against github.com/google/A2UI at commit `9c3b32b` (2026-12-03) and the live npm / PyPI registries.

## 1. Pinned versions

| What | Pin | Why |
|---|---|---|
| A2UI spec | **v1.0** (`"version": "1.0"` in every message) | `specification/versions.json` marks v1.0 `current` |
| Basic catalog | `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json` | the only catalog we render |
| `@a2ui/react` | `0.17.0` | latest; supports v0.9, v0.9.1, v1.0 |
| `@a2ui/web_core` | `0.17.0` | `MessageProcessor` + `catalogs/basic/v1` export |
| `a2ui-agent-sdk` | `0.13.0` | has `ProtocolVersion.V1_0` and `a2ui.builder.v1_0` |
| `a2ui-core` | `0.8.0` | required by agent-sdk (`>=0.8,<0.9`) |
| `a2ui-a2a` | `0.5.0` | A2A extension helpers (`create_a2ui_parts`, `try_activate_a2ui_extension`) |
| `google-adk` | `2.15.1` | latest; `a2ui-a2a` with `a2a-sdk` 1.x needs `>=2.14.0` |
| `litellm` | resolved by `google-adk[extensions]` (`>=1.84,<1.106.3`) | ADK's `LiteLlm` wrapper |
| Python | 3.13 | prompt |

All `@a2ui/*` and `a2ui-*` are pinned with `==` / exact versions: every 0.x minor has shipped breaking changes.

## 2. Message types we use

**Agent → renderer** (`specification/v1_0/json/agent_to_renderer.json`)

- `createSurface` — once per case: `surfaceId`, `catalogId`, `components` (flat list, one `id: "root"`) and the initial `dataModel` in the same message (v1.0 allows this).
- `updateDataModel` — every change after that, scoped by JSON Pointer `path`: the whole `/sections/{i}` item for content changes (edit, regenerate, reject), only `/sections/{i}/status` for approve and only `/sections/{i}/selectedEvidence` for evidence (so the section's unsaved inputs are never reset), plus `/progress` and `/audit/{n}` (the new row's index). This is how "only that card + the progress indicator" updates: the component tree never changes, only the bound data.
- `updateComponents` — only if a structure change is unavoidable (not expected).

Not used: `deleteSurface`, `callRendererFunction`, `agentFunctionResponse`.

**Renderer → agent** (`renderer_to_agent.json`)

- `action` — `name`, `surfaceId`, `sourceComponentId`, `timestamp`, `context` (resolved from `@path` bindings at click time).
- `error` — renderer errors (e.g. `UNKNOWN_COMPONENT_TYPE`) are forwarded to the backend and logged.

## 3. UI shape on the basic catalog

- 7 section cards (`section_card`) and the audit log are **templates over arrays**: `List.children = DynamicChildList(path="/sections", template=section_card)`; inside the template, relative paths (`{"@path": "text"}`) bind to the item.
- Per-section actions are Buttons with `action.event.name` = `approve | edit_save | regenerate | reject | show_evidence` and `context` = `{caseId, sectionKey, text/draftText/instruction/reason via @path}`.
- Inline edit / instruction / reason inputs are `TextField`s bound to `/sections/N/draftText`, `/sections/N/instruction`, `/sections/N/reason`. They write locally; nothing is sent until a Button fires.
- Approval blocking: the Approve button uses `@checks` bound to `/sections/N/unsupportedCount == 0`, and the server rejects `approve` regardless (UI is never trusted).
- Transaction details on chip click: a `Modal` per section bound to `/sections/N/selectedEvidence`, filled by an `updateDataModel` after `show_evidence`.

## 4. How actions flow back

```
Button click → MessageProcessor actionHandler → {version:"1.0", action}
  → A2A message (DataPart, metadata.mimeType "application/a2ui+json", data: [ ...messages ])
  → backend AgentExecutor: validate payload (schema, case/section ownership) → audit log (SQLite)
  → tool call / draft_section (LLM or mock) → validator
  → A2A response DataPart: [ updateDataModel, ... ] → MessageProcessor.processMessages → React re-renders bound nodes
```

- Transport: **A2A** (the official samples' transport) via `a2a-sdk` 1.x (`create_agent_card_routes` + `create_jsonrpc_routes` on a Starlette app) + uvicorn, with the A2UI extension URI `https://a2ui.org/a2a-extension/a2ui/v1.0`. The client sends `a2uiRendererCapabilities = {"1.0": {"supportedCatalogIds": [basic v1]}}` in message metadata.
- Extra REST routes on the same Starlette app: `GET /audit/{case_id}`, `GET /export/{case_id}` (Markdown + JSON).

## 5. Where this differs from the prompt (docs win)

1. **Folders:** `backend/` and `frontend/` instead of `agent/` and `web/` — Mostafa's instruction. Seed data stays in `backend/data/seed/`.
2. **No v1.0 ADK + React sample exists.** `restaurant_finder` + `samples/client/react/shell` are v0.8/v0.9 only; `decision_playground` is v1.0 but Lit + experimental. We port the shell pattern to v1.0 (extension URI, `a2uiRendererCapabilities`, DataPart `data` as an array, client-side dedupe of repeated `createSurface`).
3. **No Badge / Chip component in v1.0.** Evidence chips = borderless `Button`s around `Text` in a `Row`; status = `Text variant:"caption"`. We do not add a custom catalog (security story = basic catalog only).
4. **Text has no h1–h5 in v1.0** (only `caption` | `body`; simple Markdown; links and images are dropped by us). Headings use Markdown `#`. Raw HTML is escaped/sanitized by `@a2ui/markdown-it`. Links and images are removed by `renderPlainMarkdown` in `App.tsx` (`<img>` deleted, `<a>` unwrapped to its text) after sanitizing, so model text cannot make the browser fetch a URL; a Vitest case covers it.
5. **Card takes one child** → each card wraps a `Column`.
6. **Unknown components are dropped silently by React** (no placeholder since 0.15.0). The `UNKNOWN_COMPONENT_TYPE` error is raised at render time and dispatched on the surface, so `MessageProcessor`'s `errorHandler` (message-processing errors only) never sees it. We subscribe to `processor.model.onError` instead, which receives both kinds once: the error is logged in the browser and sent to the backend as `{"version":"1.0","error":{...}}`, where it is logged and audited as `renderer_error`. The test asserts both.
7. **`A2uiSchemaManager` is gone** (removed in agent-sdk); older tutorials using it are stale.
8. **The UI is built deterministically in Python** with `a2ui.builder.v1_0`, not generated by the LLM. The LLM only writes section text + citations. This is stronger for the security audience (the model cannot choose components at all) and makes mock mode trivial. Every outbound payload is validated against the v1.0 basic catalog (`validate_payload` in `server.py`); an invalid one is logged and not sent.

9. **`a2ui-adk` is not installed.** Its toolset/instruction exist to let the LLM emit A2UI; here the LLM never emits UI (point 8). `a2ui-a2a` + `a2ui-agent-sdk` cover parts, extension activation and validation.
10. **Orchestration is deterministic.** The A2A executor calls `draft_section()` directly per section; in live mode that runs the ADK `LlmAgent` `sar_drafter` (with the data tools) to write the text. The LLM never decides which action happens next.

## 6. Model config

- `LLM_MODE=mock|live` (default `mock`).
- `LLM_MODEL` → ADK `LiteLlm(model=...)`, e.g. `openai/<name>` with `OPENAI_API_BASE` pointing at an on-prem OpenAI-compatible endpoint; `gemini/gemini-...` + `GEMINI_API_KEY` as a dev fallback. No Google Cloud dependency.
- `PROMPT_VERSION` constant in code, logged with every generation.

## 7. HeroUI presentation (same basic catalog)

- **The frontend renders the basic catalog with HeroUI.** `frontend/src/catalog/` registers HeroUI implementations of `Text, Button, Card, Row, Column, List, Divider, Icon, TextField, Modal` under the basic catalog ID with the stock `*Api` schemas and `BASIC_FUNCTIONS`; the 8 types the SAR surface doesn't use keep the stock web components (the React renderer hosts both in one catalog). The agent's JSON is unchanged in kind: basic catalog only, validated on the way out.
- **Presentation hints, not behaviour.** v1.0 `@metadata` only allows `extensions`, so hints are `"@metadata": {"extensions": {...}}`. Without them a component renders plainly. The full list:
  - `layout: "rail"` (Column): sticky right rail.
  - `progressBar: true` (Text): draws a progress bar from `N / M` in the text.
  - `hideWhenDisabled: true` (Button): not rendered while its `@checks` fail (the audit Diff button on rows without a diff).
  - `hideWhenEmpty: true` (Text): renders nothing while its text is empty.
  - `card: true` (Text): renders the text inside a card (the assembled narrative, so no empty card shows before assembly; spec R5's "Text as its own card" option instead of a Card-level hint).
  - `modalAction: "save" | "cancel"` (Button inside a Modal): Save closes the modal after its action; Cancel closes it and restores the modal's text fields to their values when it opened.
  - `chip: true` (Button): chip styling (evidence chips).
  - `layout: "stickyHeader"` (Card): sticks under the top bar; once scrolled past its own height it is "condensed".
  - `stickyPart: "condensed" | "full"` (Text, Column inside a sticky header): shown only in that state (the one-line `CASE · party · typology · N / 7 approved`, or the full header).
  - `accordion: true` (Card), `accordionHeader: true` (Row: the disclosure button that toggles), `accordionBody: true` (Column: hidden while closed). Cards start open.
  - `collapseWhen: "<value>"` (Text inside an accordion): closes the accordion whenever its resolved text becomes that value (the section status `approved`); the user can reopen it.
  - `editedFlag: "<path>"` + `savedPath: "<path>"` (TextField): typing also writes `editedFlag` = (value != the value at `savedPath`). The basic catalog has no string-equality function (`regex` takes only a static pattern), so Approve (`not(edited)`) and Approve with changes (`edited`) are driven by this client-side flag; the server sends `edited: false` with every section item it writes and still refuses an approve whose `draftText` differs from the saved text.
  - `quietChecks: true` (Button): its failed-check message is screen-reader only (Approve with changes, whose "No changes yet." would otherwise always show).
- **Reject reasons** (`store.REJECT_REASONS`): a basic `ChoicePicker` (rendered as a HeroUI Select) bound to `rejectReason` (a string list); the action sends `reasonCode` = `rejectReason/0` and `notes`. Save's `@checks`: `required(rejectReason)` and `or(not(regex(formatString("${rejectReason/0}"), "^other$")), required(rejectNotes))` (`formatString` turns a missing value into "" so `regex` always gets a string). The server re-validates both; the audit note is `code` or `code: notes`.
- **`approve_with_changes`** saves the text (an `edit` row with diff), re-validates, then approves (`approve` row) or keeps the draft (`approve_blocked` row with the unsupported count).
- **Icons use the basic catalog's closed `Icon.name` enum only** (spec R3), literal or bound (`statusIcon` ∈ `check | close | error | info`). The frontend maps enum names to Material Symbols (`refresh` → `autorenew`, `payment` → `receipt_long`, `check` → `check_circle`, others the same name), bundled offline from `@iconify-json/material-symbols`; an unknown name renders nothing.
- **Modal trigger contract (no `<button>` in `<button>`).** A trigger that contains a Button (the evidence chip Row, the audit Diff button) renders as-is and each Button opens the modal after its own action; any other trigger (`Row[Icon, Text]` for Edit / Regenerate / Reject) is wrapped by the Modal in its own button.
- **`LOCAL_ONLY` no-op action** (`ui.py`): Buttons that only open or close a modal (Diff, Cancel) carry `{"functionCall": {"call": "formatString", "args": {"value": ""}}}`, a side-effect-free local call, because `Button.action` is required and an event would reach the server as an unknown action (audited as a rejected payload).
- **Display fields built by the backend:** section `statusIcon`; audit row `time` (HH:MM:SS of the UTC `ts`) and `hasDiff`. Exports and the audit trail endpoint are unchanged.
