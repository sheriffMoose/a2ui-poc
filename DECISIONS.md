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

- Transport: **A2A** (the official samples' transport) via `a2a-sdk` 1.x (`create_agent_card_routes` + `create_jsonrpc_routes`, appended to a FastAPI app by `app.common.service.create_app`) + uvicorn, with the A2UI extension URI `https://a2ui.org/a2a-extension/a2ui/v1.0`. The client sends `a2uiRendererCapabilities = {"1.0": {"supportedCatalogIds": [basic v1]}}` in message metadata.
- Extra REST routes on the same app, as a FastAPI `APIRouter`: `GET /audit/{case_id}`, `GET /export/{case_id}?format=md|json` (Markdown + JSON).
- **One package `backend/app`, FastAPI per service, separate processes** (restructure, Dec 3): `app.common` (shared A2A/A2UI/db/LLM helpers and the app factory), `app.sar` (`python -m app.sar`, :10002) and `app.aml.<agent>` (`python -m app.aml.<agent>`, :10100–10103). Why: one import root instead of two top-level packages that copied the server boilerplate, and FastAPI gives typed REST routes; each service stays its own process so an agent can still be stopped on its own (prompt-5's error-card demo).

## 5. Where this differs from the prompt (docs win)

1. **Folders:** `backend/` and `frontend/` instead of `agent/` and `web/` — Mostafa's instruction. Seed data stays in `backend/data/seed/`.
2. **No v1.0 ADK + React sample exists.** `restaurant_finder` + `samples/client/react/shell` are v0.8/v0.9 only; `decision_playground` is v1.0 but Lit + experimental. We port the shell pattern to v1.0 (extension URI, `a2uiRendererCapabilities`, DataPart `data` as an array, client-side dedupe of repeated `createSurface`).
3. **No Badge / Chip component in v1.0.** Evidence chips = borderless `Button`s around `Text` in a `Row`; status = `Text variant:"caption"`. We do not add a custom catalog (security story = basic catalog only).
4. **Text has no h1–h5 in v1.0** (only `caption` | `body`; simple Markdown; links and images are dropped by us). Headings use Markdown `#`. Raw HTML is escaped/sanitized by `@a2ui/markdown-it`. Links and images are removed by `renderPlainMarkdown` in `App.tsx` (`<img>` deleted, `<a>` unwrapped to its text) after sanitizing, so model text cannot make the browser fetch a URL; a Vitest case covers it.
5. **Card takes one child** → each card wraps a `Column`.
6. **Unknown components are dropped silently by React** (no placeholder since 0.15.0). The `UNKNOWN_COMPONENT_TYPE` error is raised at render time and dispatched on the surface, so `MessageProcessor`'s `errorHandler` (message-processing errors only) never sees it. We subscribe to `processor.model.onError` instead, which receives both kinds once: the error is logged in the browser and sent to the backend as `{"version":"1.0","error":{...}}`, where it is logged and audited as `renderer_error`. The test asserts both.
7. **`A2uiSchemaManager` is gone** (removed in agent-sdk); older tutorials using it are stale.
8. **The UI is built deterministically in Python** with `a2ui.builder.v1_0`, not generated by the LLM. The LLM only writes section text + citations. This is stronger for the security audience (the model cannot choose components at all) and makes mock mode trivial. Every outbound payload is validated against the v1.0 basic catalog (`validate_payload` in `app/sar/server.py`); an invalid one is logged and not sent.

9. **`a2ui-adk` is not installed.** Its toolset/instruction exist to let the LLM emit A2UI; here the LLM never emits UI (point 8). `a2ui-a2a` + `a2ui-agent-sdk` cover parts, extension activation and validation.
10. **Orchestration is deterministic.** The A2A executor calls `draft_section()` directly per section; in live mode that runs the ADK `LlmAgent` `sar_drafter` (with the data tools) to write the text. The LLM never decides which action happens next.

## 6. Model config

- `LLM_MODE=mock|live` (default `mock`).
- `LLM_MODEL` → ADK `LiteLlm(model=...)`, e.g. `openai/<name>` with `OPENAI_API_BASE` pointing at an on-prem OpenAI-compatible endpoint; `gemini/gemini-...` + `GEMINI_API_KEY` as a dev fallback. No Google Cloud dependency.
- `PROMPT_VERSION` constant in code, logged with every generation.
