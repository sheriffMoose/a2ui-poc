# Presentable SAR Review (HeroUI + Material Symbols) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Render the existing A2UI v1.0 SAR-review surface with HeroUI + Material Symbols in layout B (main column + sticky right rail), without the agent leaving the basic catalog.

**Architecture:** The frontend registers HeroUI React implementations of the basic-catalog components under the basic catalog ID (same `*Api` schemas from `@a2ui/web_core/catalogs/basic/v1`), plus a HeroUI app shell. The backend's `ui.py` rebuilds the surface for layout B, adds icons/modals/presentation hints in `@metadata.extensions`, and adds a few display fields (`statusIcon`, audit `time`/`hasDiff`). Behaviour, actions, validator and audit are unchanged.

**Tech Stack:** as today, plus `@heroui/react` + `@heroui/styles` 3.2.x, `tailwindcss` 4.3.x (`@tailwindcss/vite`), `@iconify/react` 6.x, `@iconify-json/material-symbols` (exact pins; copy versions from `study-plans/package.json`).

**Spec:** `docs/superpowers/specs/2026-12-03-heroui-presentation-design.md` (its "Builder-check resolutions" R1–R6 override earlier decisions where they conflict).

## Global Constraints

- The agent emits only basic-catalog v1.0 components, catalog ID `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json`; outbound `validate_payload` in `server.py` must keep passing for every message.
- Presentation hints only in `"@metadata": {"extensions": {...}}` with identifier keys: `layout: "rail"`, `progressBar: true`, `hideWhenDisabled: true`, `hideWhenEmpty: true`, `modalAction: "save" | "cancel"`, `chip: true`, `tone: "<name>"` (builder may add a hint only if R1–R6 need it; list every hint in DECISIONS.md).
- `Icon.name` literals only from the basic catalog enum (`web_core/src/catalogs/basic/v1/…/basic_components.ts:94-155`); data-bound icon values must also be enum names. Frontend maps enum → `material-symbols:<name>` (mapping: `refresh`→`autorenew`, `payment`→`receipt_long`, `check`→`check_circle` for status; others same name; unknown → render nothing).
- Model/investigator text keeps going through `renderPlainMarkdown` (links/images stripped).
- Banner text `SYNTHETIC DATA – POC`; user `demo.investigator`.
- Light theme only; demo viewport 1280×900.
- Ruff/prettier; commits `heroui - <what>` ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. A Save in a modal whose action the server rejects (e.g. edit over 20 000 chars) → modal closes and the rejection is visible in the audit rail, nothing crashes. (Task 3 e2e-free Vitest `modal closes after save and restores on cancel` covers close/restore; server rejection stays covered by pytest.)
2. Reopening a case (second click on its tab) → no duplicate surface, layout intact. (Task 1 keeps `reopening a case does not recreate the surface`.)
3. A surface message with an unknown component → still dropped, logged, reported to the agent under the HeroUI catalog. (Task 1 keeps `guardrails.test.tsx`.)
4. Section text with `![x](http://x)` → no `<img>` in HeroUI Text either. (Task 1 keeps the markdown stripping test.)
5. Long audit logs (50+ rows) → the rail scrolls inside itself, page layout doesn't grow sideways. (Task 3 screenshot check after approving all sections + several edits.)

---

## File Structure

```
frontend/
  package.json, vite.config.ts (tailwind plugin), src/index.css (tailwind + heroui styles)
  src/catalog/index.ts        heroCatalog: Catalog(basic ID, '1.0', [impls], basic functions)
  src/catalog/icons.ts        enum → material-symbols name map + <SymbolIcon name/>
  src/catalog/*.tsx           one file per component: Text, Button, Card, Row, Column, List, Divider, Icon, TextField, Modal
  src/App.tsx                 HeroUI shell (top bar, case tabs, export dropdown, alerts), uses heroCatalog
  src/catalog.test.tsx        HeroUI catalog behaviours
backend/sar/ui.py             layout B surface, icons, modals, hints
backend/sar/actions.py        statusIcon in build_section; audit row time/hasDiff
backend/tests/test_ui.py      surface assertions
```

---

### Task 1: HeroUI catalog + app shell on today's surface

**Files:** Create `frontend/src/catalog/{index.ts,icons.ts,Text.tsx,Button.tsx,Card.tsx,Row.tsx,Column.tsx,List.tsx,Divider.tsx,Icon.tsx,TextField.tsx,Modal.tsx}`, `frontend/src/index.css`, `frontend/src/catalog.test.tsx`; modify `frontend/package.json`, `vite.config.ts`, `src/main.tsx`, `src/App.tsx`, existing Vitest/e2e only where selectors change.

**Interfaces — Produces:**
- `heroCatalog` (`src/catalog/index.ts`): a `Catalog<ReactCatalogComponent>` with id = basic catalog ID, version `'1.0'`, the 10 HeroUI implementations (built with `createComponentImplementation(<X>Api, …)` from `@a2ui/react` and `<X>Api` from `@a2ui/web_core/catalogs/basic/v1`), the basic catalog's function implementations (so `formatString`, `numeric`, `required` work), and — if the renderer supports mixing — the stock implementations for the 8 unused types; otherwise omit them (record which in the report).
- `extensionsOf(props): Record<string, unknown>` helper reading `@metadata.extensions` (used by all impls).
- `SymbolIcon({ name, className })` and `symbolFor(enumName): string | undefined` in `icons.ts`.
- Hint handling that needs no backend yet: Button `hideWhenDisabled`, Card `layout` ignored for now.

- [ ] **Step 1: Failing tests** (`src/catalog.test.tsx`):
  - `renders basic components through HeroUI` — feed `createSurface` with Card>Column[Text "# Title", Button(primary, child Text "Approve")] → HeroUI button element present (assert a HeroUI-specific class/attribute you choose, e.g. `data-slot` or the component's class), text "Title" rendered as a heading.
  - `approve is disabled while a claim is unsupported` — surface with the real `section_card` shape (use `src/fixtures` or a minimal copy) and `unsupportedCount: 1` → Approve button `toBeDisabled()`; with `0` → enabled.
  - `icon maps enum names to material symbols` — `symbolFor('refresh') === 'material-symbols:autorenew'`, `symbolFor('payment') === 'material-symbols:receipt_long'`, `symbolFor('nope') === undefined`.
- [ ] **Step 2:** `npx vitest run src/catalog.test.tsx` → FAIL.
- [ ] **Step 3: Implement** deps (exact pins), Tailwind 4 via `@tailwindcss/vite`, HeroUI styles import, the 10 implementations (TextField two-way binding via the props' setter the Api provides; Text renders Markdown via `MarkdownContext`; Modal renders trigger without nesting `<button>` in `<button>`), `heroCatalog`, and the shell: HeroUI top bar with red `SYNTHETIC DATA – POC` chip, case tabs, `demo.investigator`, Export dropdown (three links, same URLs as today), HeroUI alerts for `agentText`/`error`. Swap `basicCatalog` → `heroCatalog` in `MessageProcessor`.
- [ ] **Step 4:** `npx vitest run` (all 5 old + 3 new pass), `npx tsc -b`, `npx prettier --check src e2e`.
- [ ] **Step 5:** `npx playwright test --trace off` → the existing demo e2e still passes (update selectors only if HeroUI changes roles/labels; behaviour unchanged).
- [ ] **Step 6: Commit** `heroui - catalog and app shell`.

### Task 2: Backend surface for layout B (icons, modals, hints, display fields)

**Files:** modify `backend/sar/ui.py`, `backend/sar/actions.py` (`build_section`, audit row building), `backend/tests/test_ui.py`, `backend/tests/test_actions.py`, regenerate `frontend/src/fixtures/*` with `backend/sar/record_fixture.py`, `DECISIONS.md` (hints list + R1/R3 notes).

**Interfaces — Consumes:** Task 1 hint names. **Produces:**
- Section item gains `statusIcon`: `"check"` when approved, `"error"` when `unsupportedCount > 0`, `"close"` when rejected, else `"info"` (all enum names).
- Audit row gains `time` (`HH:MM:SS` from `ts`) and `hasDiff` (`bool(diff)`).
- Surface tree: `root = Row[ Column(id="main", weight≈3)[header Card, List over /sections, narrative Card], Column(id="rail", weight 1, extensions {layout:"rail"})[progress Card(Text /progress/label with {progressBar:true}, Assemble Button with icon "check"), audit Card(List over /audit)] ]`.
- Section card: header Row [Text "## ${title}", Icon(name=@path statusIcon), Text validationLabel caption, Text status caption]; narrative Text; evidence chips (Button with extensions {chip:true}, child Row[Icon "payment", Text id], same modal as today); action Row [Approve (primary, Icon "check", existing @checks + draftText context), Edit Modal, Regenerate Modal, Reject Modal]. Each modal: trigger = Button-looking element (Row[Icon, Text]) per Task 1's Modal impl, content = Column[TextField bound as today, Row[Save Button {modalAction:"save"} with the existing action, Cancel Button {modalAction:"cancel"}]]. Regenerate/Reject Save get `@checks` requiring non-empty `instruction`/`reason` (use the catalog's `required` function). Icons: Edit "edit", Regenerate "refresh", Reject "close".
- Audit row template: Row[Text "${time}", Text "${action}", Text "${section}", Diff Modal (trigger Button with `@checks` on `hasDiff` and {hideWhenDisabled:true}; content Text with the diff in a fenced code block)].
- Narrative card at the bottom of main: Text bound to `/assembled/markdown` with {hideWhenEmpty:true} inside a Card tagged {hideWhenEmpty:true} (Task 3 implements the hiding).

- [ ] **Step 1: Failing tests:** `test_ui.py::test_layout_b_rail_tagged` (root is Row, second child Column carries `@metadata.extensions.layout == "rail"`), `test_ui.py::test_only_enum_icon_names` (every literal Icon name in the flattened surface is in the v1 basic enum — load the enum from `a2ui.builder.v1_0` `IconName`), `test_ui.py::test_surface_validates` (existing `validate_payload` passes), `test_actions.py::test_status_icon_values` (approved→check, unsupported→error, rejected→close, draft supported→info), `test_actions.py::test_audit_rows_have_time_and_hasdiff`.
- [ ] **Step 2:** `uv run pytest -q` → new tests FAIL.
- [ ] **Step 3: Implement** with the `a2ui.builder.v1_0` builders (`extensions=` for hints).
- [ ] **Step 4:** `uv run pytest -q` all pass; `uv run ruff check . && uv run ruff format --check .`; regenerate fixtures; `npx vitest run` still passes.
- [ ] **Step 5: Commit** `heroui - layout B surface with icons, modals and hints`.

### Task 3: Hint behaviours, e2e, screenshots, docs

**Files:** modify `frontend/src/catalog/{Card,Column,Text,Button,Modal}.tsx`, `frontend/src/catalog.test.tsx`, `frontend/e2e/demo.spec.ts`, `README.md`, refresh `docs/screenshots/*.png` (same 7 names; commit them).

**Interfaces — Consumes:** Task 2 surface + hints.
- Column `layout:"rail"` → sticky (`position: sticky; top: <top bar height>`), audit Card inside it scrolls (`max-height: calc(100vh - top bar - progress card)`).
- Text `progressBar:true` → parse `/(\d+)\s*\/\s*(\d+)/` from resolved text, render HeroUI progress bar + the label.
- Text/Card `hideWhenEmpty:true` → render nothing when the (first) Text resolves to empty; the Card checks via the resolved props it has (builder chooses the mechanism; outcome: no empty card before assembly).
- Modal: Save (`modalAction:"save"`) closes after dispatch; Cancel or dismiss restores the content's bound TextField paths to their values at open time (client-side data-model write).
- Button `chip:true` → HeroUI chip styling.

- [ ] **Step 1: Failing tests** (`catalog.test.tsx`): `modal closes after save and restores on cancel` (open Edit, type, Cancel → field back to original; open, type, Save → action dispatched with typed text, modal closed); `progress bar reflects label` ("2 / 7 sections approved" → bar value 2 of 7); `narrative card hidden until assembled` (empty → no "SAR narrative" text/card; non-empty → visible); `diff button only on rows with a diff`.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** `npx vitest run`, `npx tsc -b`, prettier clean.
- [ ] **Step 5: e2e.** Update `demo.spec.ts` for the modal flows (Regenerate: open modal → fill Instruction → Save; Edit Why: open Edit → fill → Save; then Approve) keeping every existing assertion (progress counts, "1 unsupported claim", edit diff visible via the Diff modal or row, assemble preview, export content types). `npx playwright test --trace off` → PASS.
- [ ] **Step 6: Screenshots + docs.** Re-capture the 7 screenshots in `docs/screenshots/` at deviceScaleFactor 2 (same names; 04 now shows the rail with the Diff modal open on the Why edit). Look at each; fix anything ugly (overflow, clipped text, misaligned rail). README: one line under architecture — "HeroUI renders the basic catalog: same agent JSON, bank design system". Commit `heroui - hint behaviours, e2e, screenshots`.

---

## Self-review notes

- Spec coverage: decisions 1 (T1), 2/R1 (T2 hints, T3 behaviours), 3/R2 (T2 layout, T3 bar), 4/R3/R4 (T2 card + modals, T3 modal behaviour), 5/R3 (T2 statusIcon), 6/R6 (T2 rows, T3 diff button), 7 (T1 shell), 8/R3 (T1 icons), 9 (T1/T3 tests, T3 screenshots), R5 (T2 narrative card, T3 hiding).
- Names consistent: hint keys listed once in Global Constraints and reused.
