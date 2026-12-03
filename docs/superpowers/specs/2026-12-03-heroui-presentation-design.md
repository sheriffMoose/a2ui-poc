# Presentable SAR review: HeroUI + Material Symbols — design

Date: 2026-12-03. Status: approved approach and layout; this doc awaits Mostafa's sign-off.

## Intent

Make the prompt-4 POC look like a product for its three demo audiences (investigators, compliance/audit, security/architecture). It should feel like the bank's own design system rendering what the agent sends, which is A2UI's core claim: **the agent sends the same approved basic-catalog JSON; the host renders it natively with its design system.**

## Goals

- HeroUI look throughout (app shell and every A2UI component), Material Symbols icons.
- Layout B: a top bar (synthetic-data badge, case tabs, signed-in user, export menu); a main column (case header + 7 section cards) that scrolls; a sticky right rail with progress, Assemble and the live audit log.
- Section cards stay compact: Edit, Regenerate and Reject each open a modal with their input + Save, instead of three always-open text fields.
- Status reads at a glance: a coloured Material Symbols icon next to the validation label.
- The demo script, all existing tests (pytest 54, Vitest 5, Playwright e2e) and the guardrails keep passing, updated where selectors change.

## Non-goals

- No custom catalog: the agent still emits only basic-catalog v1.0 components with catalog ID `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json`.
- No dark mode, no responsive/mobile layout beyond not breaking at 1280 px wide (the demo screen).
- No new backend features (actions, validator, audit, exports unchanged in behaviour).
- No live-LLM work.

## Anti-goals (failure even if it works)

- The agent sending anything outside the basic catalog, or the frontend accepting components the catalog doesn't define (the guardrail test must still prove unknown components are dropped and reported).
- Model/investigator text rendered as anything but sanitized Markdown with links and images stripped (today's `renderPlainMarkdown`).
- A demo step that silently stops working, or the audit log no longer showing the edit diff.

## Constraints

- A2UI v1.0, `@a2ui/react` 0.17.0, `@a2ui/web_core` 0.17.0 (pinned).
- Match the tracker app's (study-plans) stack: `@heroui/react` + `@heroui/styles` ^3.2.6, `tailwindcss` ^4.3.3, `@iconify/react` ^6.0.2, `@iconify-json/material-symbols` (icons as `material-symbols:<name>-rounded` etc., as in `study-plans/src/components/Icon.tsx`). Pin exact versions in this repo.
- Prettier for TS, ruff for Python; minimal code.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (picked)** | HeroUI React implementations of the basic-catalog components, registered under the same basic catalog ID with the exported `*Api` schemas (`ButtonApi`, `CardApi`, …) via `createComponentImplementation` and a `Catalog` from `@a2ui/web_core`; HeroUI app shell; A2UI `Icon` → Material Symbols. Backend changes only the surface it builds (icons in buttons, modals, `@metadata` hints, layout). | Real HeroUI look; strengthens the security slide. ~2–3 h. Status badges use Icon+Text (no Chip/Badge in the catalog). |
| B | CSS-variable theming of the stock basic web components; HeroUI only in the shell. | ~45 min, but cards still look generic. |
| C | Custom catalog (`SectionCard`, `EvidenceChip`, `StatusBadge`). | Richest, but breaks "basic catalog only" and is the most work. |

Mostafa picked A, then layout B (main column + sticky right rail) over single-column and three-pane.

## Decided (by Mostafa)

- Approach A; HeroUI + Material Symbols; layout B.

## Design (my calls, accepted with "good")

1. **Catalog**: `frontend/src/catalog/` holds one HeroUI implementation per basic component the surface uses — `Text, Button, Card, Row, Column, List, Modal, TextField, Icon, Divider` — each built on the exported `*Api` from `@a2ui/web_core/catalogs/basic/v1`, assembled into a `Catalog` with the basic catalog's ID and protocol version `'1.0'`, plus the basic catalog's functions (so `formatString`, `numeric` checks keep working). `MessageProcessor` gets this catalog instead of `basicCatalog`. Components the surface never uses (Image, Video, AudioPlayer, Tabs, CheckBox, ChoicePicker, Slider, DateTimeInput) may fall back to the stock basic implementations if mixing is supported; otherwise they're simply absent and therefore dropped + reported like any unknown type. Builder decides which, and says so.
2. **Layout hints via `@metadata`** (a common field every basic component allows): the agent tags components with presentational hints the HeroUI implementations read, e.g. `{"layout": "rail"}` on the rail Column (sticky), `{"tone": "subtle"}` etc. Hints are optional; without them a component renders plainly. Hints are documented in DECISIONS.md as "presentation hints, not behaviour".
3. **Surface layout (backend `ui.py`)**: `root = Row[ main Column (weight ~2.5): header Card, List over /sections ; rail Column (weight 1, metadata layout=rail): progress+Assemble Card, audit Card ]`. Progress shows a bar (HeroUI `ProgressBar`-style) driven by `/progress/approved` and `/progress/total` — rendered from Text/Row in the catalog? → the builder may render progress as Text + a visual bar in the Card implementation keyed by a `@metadata` hint (e.g. `{"progress": "/progress"}`), since the basic catalog has no progress component. Keep it one hint, documented.
4. **Section card**: header row = title + status Icon (name bound to `statusIcon`: `check_circle` when supported/approved, `error` when unsupported, `block` when rejected) + validation label + status label; narrative Text; evidence chips (small HeroUI chip-styled Buttons with a `receipt_long` icon) that open the transaction details modal; action row = `Approve` (primary, `check` icon, disabled by the existing `@checks`), `Edit` (`edit`), `Regenerate` (`autorenew`), `Reject` (`close`). Edit/Regenerate/Reject are `Modal`s whose trigger is the button-looking element and whose content holds the TextField + Save button. The modal closes after its Save button's action is dispatched.
5. **Section data additions** (backend `build_section`): `statusIcon` (and the tone the Icon implementation colours by name: `check_circle` green, `error` red, `block` grey, `hourglass_empty` neutral). No other data shape changes.
6. **Audit rows**: time (HH:MM:SS), action, section as one line; rows with a diff get a small `Diff` button opening a modal with the diff in a monospace block. Replaces today's single FormatString with everything inline.
7. **App shell (frontend only)**: HeroUI top bar with the red "SYNTHETIC DATA – POC" badge, case tabs (CASE-001/002/003), "demo.investigator" avatar/label, and an Export dropdown (Narrative MD, Narrative JSON, Audit trail JSON). Agent text-only replies and errors show as HeroUI alerts.
8. **Icon mapping**: A2UI `Icon.name` (basic catalog enum names like `check`, `edit`, `refresh`, `warning`, `close`, or any name the agent binds) → `material-symbols:<snake-name>-rounded` via a small lookup with a fallback to the name itself; unknown icon names render nothing (no crash).
9. **Tests**: update Playwright/Vitest selectors for the modal flows (open Edit → fill → Save); keep the guardrail test (unknown component dropped + reported) and the markdown link/image stripping test; add one Vitest that renders a section card through the HeroUI catalog and asserts the Approve button is disabled when `unsupportedCount > 0`. Refresh `docs/screenshots/` at the end.

## Builder-check resolutions (my calls; these override the decisions above where they conflict)

- **R1 Hints live in `@metadata.extensions`.** v1.0 `validateMetadata` (`web_core/src/common/metadata.ts:71-87`) only allows `extensions`. So every hint is `"@metadata": {"extensions": {...}}` (Python builder `extensions=`), keys are plain identifiers: `layout: "rail"`, `progressBar: true`, `hideWhenDisabled: true`, `modalAction: "save"|"cancel"`. Documented in DECISIONS.md as presentation hints.
- **R2 Progress bar** = the rail's progress `Text` (bound to `/progress/label`, e.g. `2 / 7 sections approved`) carries `progressBar: true`; the HeroUI Text implementation parses `N / M` from its resolved text and draws a HeroUI progress bar under it. No binderless components.
- **R3 Icons**: the surface uses only the basic catalog's closed `Icon.name` enum (`check`, `edit`, `refresh`, `close`, `payment`, `warning`, `error`, `info`, …) or a data binding whose values are enum names. The frontend maps enum names to Material Symbols (`refresh` → `autorenew`, `payment` → `receipt_long`, `check` → `check_circle` where used as status, etc.). `statusIcon` values must also be enum names (e.g. `check`, `error`, `close`, `info`); colour by name in the Icon implementation. Replaces the literal names in decisions 4, 5 and 8.
- **R4 Modal dismissal**: closing an Edit/Regenerate/Reject modal without Save restores its bound field to the section's saved value (`draftText` ← `text`, `instruction` ← "", `reason` ← ""), via a client-side data-model write from the Modal implementation; the modal's Save button carries `modalAction: "save"` and closes the modal after dispatch, Cancel carries `modalAction: "cancel"`. Save buttons for Regenerate and Reject get a `@checks` rule requiring a non-empty value (disabled while empty), so the server's empty-input rejection is never the only feedback. Approve's server-side unsaved-edit block stays as the safety net.
- **R5 Assembled narrative** renders as its own card at the bottom of the main column (`SAR narrative – CASE-001` heading, full text), visible only once `/assembled/markdown` is non-empty: the card's Text is bound to `/assembled/markdown` and tagged `hideWhenEmpty: true`; the HeroUI Text implementation renders nothing for empty text, and the card itself stays as a thin empty shell is NOT acceptable, so the builder either hides the Card via a Card-level hint it can evaluate from resolved props, or (simpler) makes the narrative card the Text's own styled container (a Text tagged `card: true` renders as a HeroUI Card with the heading). Builder picks; the visible result is "no empty card before assembly". The rail keeps progress + Assemble button + audit log; the audit log card scrolls within the rail (max height = viewport minus top bar).
- **R6 Audit rows** gain two fields built by the backend: `time` (HH:MM:SS from `ts`) and `hasDiff` (bool). Row = `time · action · section`; the Diff button has `@checks` on `hasDiff` and `hideWhenDisabled: true`, so it only shows on rows with a diff; it opens a modal with the diff in a monospace block.

## Left to the builder

- Exact HeroUI components per catalog type, spacing, colours (light theme, neutral greys, one accent), typography.
- How the Modal implementation renders its trigger (HeroUI Button wrapper vs clickable element) as long as there is no nested `<button>` in `<button>`.
- Whether evidence chips get one modal per chip or keep the shared modal.
- Whether unused basic components fall back to stock or are omitted (decision 1).
