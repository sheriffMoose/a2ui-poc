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
- Per-section actions are Buttons with `action.event.name` = `approve | approve_with_changes | regenerate | reject | show_evidence | assemble` and `context` = `{caseId, sectionKey, draftText/instruction/reasonCode/notes via @path}`.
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

## 7. HeroUI presentation (same basic catalog)

- **The frontend renders the basic catalog with HeroUI.** `frontend/src/catalog/` registers HeroUI implementations of `Text, Button, Card, Row, Column, List, Divider, Icon, TextField, Modal, ChoicePicker (Select), Tabs` under the basic catalog ID with the stock `*Api` schemas and `BASIC_FUNCTIONS`; the 6 types the SAR surface doesn't use keep the stock web components (the React renderer hosts both in one catalog). The agent's JSON is unchanged in kind: basic catalog only, validated on the way out.
- **Presentation hints, not behaviour.** v1.0 `@metadata` only allows `extensions`, so hints are `"@metadata": {"extensions": {...}}`. Without them a component renders plainly. The full list:
  - `layout: "rail"` (Column): the sticky right rail, full height under the top bar; its last child (the audit card) fills it and scrolls inside, pinned to the newest row.
  - `hideWhenDisabled: true` (Button): not rendered while its `@checks` fail (the audit Diff button on rows without a diff).
  - `hideWhenEmpty: true` (Text): renders nothing while its text is empty.
  - `showIf: "<data path>"` (Row, Column, Text): rendered only while the value at that path (relative to the item) is truthy: the footer's Approve / Approve with changes / Reject only while the section is `actionable` (draft); the generated narrative only once `/assembled/markdown` is set; diff segments by op.
  - `badge: true` (Text): a HeroUI Chip with the first letter capitalised; colour from the resolved text (danger: unsupported / rejected; success: supported / approved / a complete `N/N`; default otherwise). Statuses and validations get a start icon in the chip's tone, picked from the value (`draft` edit, `approved` check_circle, `rejected` cancel, `Verified` verified, `N unsupported claim(s)` error); this replaces the separate status Icon. AML workspace: screening levels and risk ratings, and the decisions `True match` / `Escalate to SAR` danger, `Needs info` / `Request more info` warning, `False match` / `Close – no concern` success. Used for the section validation (`Verified`, the display label of a fully supported section; internal fields stay `supported` / `unsupportedCount`) and status, and the header's `Approved N/7` (the only progress display, no icon).
  - `inline: true` (List, Row): children flow as inline text (the Diff dialog's segment runs).
  - `scroll: "end"` (List): scrolls inside its own box, pinned to the newest (last) item: the audit rows, under a fixed `Audit log` header, inside a card that fills the rail. `scroll: "capped"` (Column): at most ~38vh with its own scroll: the generated narrative in the case card, so the sections stay in view.
  - `diffViews: true` (Modal) + `diffView: "suggested" | "sideBySide"` (Column in its content): the Modal shows one view at a time (suggested edits first) and an icon toggle beside its close button (`view_column` / `view_agenda`, aria-label and tooltip naming the view it switches to); a fixed-height dialog (`min(70vh, 40rem)`), only the body scrolls. Basic `Tabs` can't render as a header icon, so this replaces the earlier Tabs. Side by side has no Before/After labels and a divider (`--separator`) between the columns.
  - `tone: "ai"` (Icon): filled with a purple-to-blue gradient (`#8b5cf6` → `#3b82f6`, an SVG `linearGradient` with a `useId` id), labelled "AI-generated" with a tooltip: the sparkle at the right end of the narrative's title row.
  - `diff: "equal" | "insert" | "delete"` (Text): a plain-text span (never Markdown, so fragments can't form links or markup); insert = success tone, underlined; delete = danger tone, struck through; equal = plain.
  - `richText: true` (TextField): a Tiptap Markdown editor (bold, italic, bulleted and numbered lists, undo/redo; no links, images, headings, code or raw HTML, typed or pasted) instead of the textarea. The value is a Markdown string. Used for the Reject notes and the AML disposition reason (the narrative is parsed by the validator; Regenerate's instructions are LLM input).
  - `modalAction: "save" | "cancel"` (Button inside a Modal): Save closes the modal after its action; Cancel closes it and restores the modal's text fields to their values when it opened.
  - `chip: true` (Button): chip styling (evidence chips).
  - `layout: "stickyHeader"` (Card): sticks under the top bar; once scrolled past its own height it is "condensed".
  - `stickyPart: "condensed" | "full"` (Text, Column inside a sticky header): shown only in that state (the one-line `CASE · party · typology`, or the full header with the generated narrative).
  - `accordion: true` (List): one HeroUI Accordion; each child is an item (several may be open; all start open). In an item, `accordionHeader: true | "<data path>"` (Row) is the trigger (a path names it with that value only: the section title, so description and badges stay out of its accessible name; the title is plain text, `Accordion.Heading` is the heading) and `accordionBody: true` (Column) the panel.
  - `collapseWhen: "<a>|<b>"` (Text in an accordion item): closes the item when its resolved text becomes one of the values (the status `approved` or `rejected`) and opens it again when the text leaves them (a Regenerate back to draft); the user can toggle it any time.
  - `editedFlag: "<path>"` + `savedPath: "<path>"` (TextField): typing also writes `editedFlag` = (value != the value at `savedPath`). The basic catalog has no string-equality function (`regex` takes only a static pattern), so Approve (`not(edited)`) and Approve with changes (`edited`) are driven by this client-side flag; the server sends `edited: false` with every section item it writes and still refuses an approve whose `draftText` differs from the saved text.
  - `quietChecks: true` (Button): its failed-check message is a tooltip (native `title` on a wrapper, since a disabled button gets no hover) plus screen-reader text, never text under the button (Approve with changes; Generate SAR narrative).
  - `hideLabel: true` (TextField): the label is for assistive tech only (the section's "Narrative" sub-header, with the actions on its line, shows it).
- **Reject reasons** (`store.REJECT_REASONS`): a basic `ChoicePicker` (rendered as a HeroUI Select) bound to `rejectReason` (a string list); the action sends `reasonCode` = `rejectReason/0` and `notes`. Save's `@checks`: `required(rejectReason)` and `or(not(regex(formatString("${rejectReason/0}"), "^other$")), required(rejectNotes))` (`formatString` turns a missing value into "" so `regex` always gets a string). The server re-validates both; the audit note is `code` or `code: notes`.
- **`approve_with_changes`** saves the text (an `edit` row with diff), re-validates, then approves (`approve` row) or keeps the draft (`approve_blocked` row with the unsupported count).
- **Icons use the basic catalog's closed `Icon.name` enum only** (spec R3), literal or bound (`statusIcon` ∈ `check | close | error | info`). The frontend maps enum names to Material Symbols (`refresh` → `autorenew`, `payment` → `receipt_long`, `check` → `check_circle`, `star` → `auto_awesome`: the AI-generated marker on the SAR narrative title, `star` being unused anywhere else; others the same name), bundled offline from `@iconify-json/material-symbols`; an unknown name renders nothing.
- **Modal trigger contract (no `<button>` in `<button>`).** A trigger that contains a Button (the evidence chip Row, the audit Diff button) renders as-is and each Button opens the modal after its own action; any other trigger (`Row[Icon, Text]` for Regenerate / Reject) is wrapped by the Modal in its own button. Either way every modal opener renders with HeroUI's `outline` variant (in the shared Modal/Button, not per call site).
- **`LOCAL_ONLY` no-op action** (`ui.py`): Buttons that only open or close a modal (Diff, Cancel) carry `{"functionCall": {"call": "formatString", "args": {"value": ""}}}`, a side-effect-free local call, because `Button.action` is required and an event would reach the server as an unknown action (audited as a rejected payload).
- **Display fields built by the backend:** section `statusIcon`, `actionable` (status is draft) and `description` (the short line under each section title); `/assembled/buttonLabel` and `buttonIcon` (`Generate SAR narrative` + `star` before a current narrative exists, `Regenerate SAR narrative` + `refresh` after; reset whenever a section change clears `/assembled`; both run the same `assemble`, which still needs 7/7 and writes a new audit row); `/assembled/body` (the narrative without its `#` title line); audit row `time` (HH:MM:SS of the UTC `ts`), `actionLabel` / `sectionLabel` / `label` (`Approve · Why`: underscores to spaces, first letter upper; `rejected_payload` → `Rejected payload`), `hasDiff`, and the word diff `diffSegments` / `beforeSegments` / `afterSegments` with `hasSegments` / `unifiedOnly` (`difflib.SequenceMatcher` over word and whitespace tokens, ops merged; over 8 000 characters the dialog shows the unified diff instead). Stored audit values, the unified `diff` and the exports are unchanged.
- **Finished sections:** approve, approve with changes and reject on an approved or rejected section are refused and audited as `rejected_payload` ("regenerate it first"); Regenerate is always allowed and returns the section to draft. (`edit_save` was removed; see the review fixes below.)
- **Routes** (`src/routes.tsx`, react-router 8.5.2): `/` → `/sar/CASE-001`, `/sar/:caseId` (opens that case on mount, on a case change and on a click on its tab; an unknown id shows an alert). `/workspace` → `/workspace/CASE-002`, `/workspace/:caseId` (the prompt-5 AML workspace, same rules). The top bar switches view (`SAR review` / `Workspace`) and keeps the case; case tabs keep the view. Vite's dev and preview servers already fall back to `index.html` (`appType: 'spa'`, the default).
- **Theme:** System / Light / Dark switch in the top bar (`contrast`, `light_mode`, `dark_mode`), saved in `localStorage` (`theme`); System follows `prefers-color-scheme` live. HeroUI themes key off the `dark` class on `<html>`, which an inline script in `index.html` sets before first paint. Colours are HeroUI theme tokens throughout (no hex or fixed greys).
- **Feature review fixes:**
  - One shared SQLite connection, requests in worker threads: every DB operation in `server.py` goes through `db(fn, *args)`, which runs it under one `threading.Lock` in `to_thread` (actions, opens, renderer errors, `/audit`, `/export`). Concurrent first opens had interleaved and failed (CASE-003 in e2e).
  - `edit_save` is gone (approve with changes replaced it): only Regenerate takes an approved or rejected section back to draft.
  - Edited text and reject notes are Markdown, never HTML: anything matching `<[a-zA-Z/!]` is refused at the boundary (`rejected_payload`); a plain `<` is fine, and the rich-text editor escapes a typed `<tag>`.
  - Approve with changes on unchanged text is refused ("no changes"), without an empty edit row.
  - `progress.label` is gone (the header badge is the only progress display); section items carry `hasCitations` (the Evidence block shows only then).
  - Compact buttons (h-7, 13px, 16px icons) for section actions, the header button and dialog footers; button labels take the button's colour (white on primary).
- **Workspace on HeroUI (prompt 5 after the merge):**
  - The Workspace `MessageProcessor` uses `[heroCatalog, amlCatalog]`: the HeroUI basic catalog (same basic catalog ID, so the agents' surfaces are unchanged) plus the AML catalog's `CounterpartyNetwork` (components carry `@catalogId`). It sits inside App's `MarkdownContext` with `renderPlainMarkdown`.
  - Panels in a two-column grid: the case summary full width, then screening + KYC, then adverse media + network; error cards take their agent's slot. Loading slots are HeroUI Skeletons in a Card (`aria-busy`).
  - `CounterpartyNetwork`: Cytoscape draws on a canvas, so it gets a literal light and dark palette (risk colours, label, label backdrop, edge), switched live from the `dark` class on `<html>`; the node list below it is HeroUI outline buttons.
  - Workspace hints (the only ones the prompt-5 agents send): `badge: true` on the screening hit's `Score … · hit/possible hit` caption and on KYC `Risk rating: …`. `badgeColor` gained the AML tones: `hit` / `high` danger, `possible` / `medium` warning, `low` success.
  - The SAR A2A client is created on first use, so the workspace never fetches the SAR agent's card.

## 8. Single-process dev mode

**Single-process dev mode (added 2026-12-03).** `backend/main.py` mounts every agent's FastAPI app on one port (8000): `/sar`, `/aml/orchestrator`, `/aml/screening`, `/aml/kyc`, `/aml/adverse_media`. Each card's interface URL carries the prefix (`build(..., base_url=...)`), CORS is set once on the top-level app, and the orchestrator still calls the specialists over A2A HTTP on the same server (allowlist defaults to the prefixed card URLs). Standalone processes (`python -m app.sar`, `python -m app.aml.<service>`) stay for compose and the agent-down demo, which single-process mode cannot show.
