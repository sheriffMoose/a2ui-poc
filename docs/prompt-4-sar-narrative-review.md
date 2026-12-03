# Build a POC: A2UI-powered SAR Narrative Review (human-in-the-loop)

## Your role and the goal
You are a senior full-stack engineer building a proof of concept for the AML investigations platform at a large bank.
The goal is to show that an AI agent can draft a Suspicious Activity Report (SAR) narrative section by section, with each section rendered as **native, interactive UI through the A2UI protocol**. The investigator reviews, edits, approves or rejects each section, and every action is logged for audit.

The POC must convince three audiences:
- **Investigators:** it's faster than writing the narrative from scratch.
- **Compliance/audit:** every sentence traces to evidence, and every human decision is logged.
- **Security/architecture:** the agent sends declarative UI data from an approved component catalog. It never sends executable code.

## Hard constraints
- **Synthetic data only.** Generate realistic but fake customers, accounts and transactions. No real names, real bank names or real account numbers. Put a visible "SYNTHETIC DATA – POC" banner in the UI.
- **On-prem friendly.** No Google Cloud dependency. The LLM must be configurable through env vars, using ADK's LiteLLM model wrapper so it can point to a local/on-prem OpenAI-compatible endpoint, with Gemini as an optional dev fallback.
- **Mock-LLM mode** (`LLM_MODE=mock`): deterministic, canned drafts so the demo runs fully offline and in CI.
- **Don't invent the protocol.** Before writing any code, read the A2UI spec and samples from https://github.com/google/A2UI (spec at a2ui.org/specification). Find the latest stable spec version (v1.0 at the time of writing) and pin it and all `@a2ui/*` / `a2ui-*` package versions. Use the exact message types, component names and data-binding rules the spec defines. If the docs and this prompt disagree, the docs win; note the difference in `DECISIONS.md`.

## Stack
- **Agent:** Python 3.13, Google ADK, `a2ui-agent-sdk` + `a2ui-adk`. Serve it with ADK's own server/runner, or a thin FastAPI app if the samples do it that way.
- **Frontend:** React (latest) + TypeScript with Vite, using the A2UI React renderer `@a2ui/react`.
- **Storage:** SQLite (via SQLModel or plain sqlite3) for cases, drafts and the audit log.
- **Tooling:** `uv` for Python, `npm` for the frontend, ruff for Python formatting/linting, prettier for TS, pytest, Vitest + React Testing Library.
- `docker compose up` brings up everything. `make dev` runs it locally without Docker.

## Domain model (synthetic seed data)
Seed 3 cases with different typologies:
1. **Structuring:** repeated cash deposits just under the reporting threshold across branches.
2. **Rapid movement of funds:** incoming wires followed by fast outgoing transfers to new counterparties.
3. **Funnel account:** many small inbound transfers from unrelated parties, then large outbound wires.

Each case has: subject(s), accounts, 30–80 transactions (each with a stable ID like `TXN-000123`), the alert(s) that triggered it, and KYC snippets (occupation, expected activity).

## The agent
An ADK agent, `sar_drafter`, with tools:
- `get_case(case_id)`, `list_transactions(case_id, filters)`, `get_kyc(subject_id)`, `summarize_activity(case_id)` (computes totals, date ranges and counterparties in Python, not with the LLM).
- `draft_section(section, case_id, instructions?)` drafts one section: **Who, What, When, Where, Why, How**, plus a **Summary**.
- **Evidence rule:** every factual claim in a draft must cite transaction/KYC IDs. A Python validator checks that each cited ID exists and that any amount, date or count stated matches the data. A claim that fails is marked **unsupported** in the UI and blocks approval of that section.

## A2UI surfaces (what the agent renders)
1. **Case header:** subject, typology, alert IDs, total suspicious amount, date range, review-progress indicator ("4 / 7 sections approved").
2. **One card per section:**
   - the editable narrative text
   - evidence chips (cited IDs); clicking a chip shows that transaction's details
   - validation status (supported / N unsupported claims)
   - actions: **Approve**, **Edit** (inline), **Regenerate with instruction** (text input such as "be more concise" or "emphasize the cash pattern"), **Reject with reason**
3. **Assemble SAR:** enabled only when all sections are approved. Produces the final narrative preview and an export (Markdown + JSON).
4. **Audit log panel:** a live list of every user action.

Use incremental updates. Approving or regenerating one section must update only that section's card and the progress indicator, not re-render the whole surface. Use the spec's data-model / update messages for this.

## User actions and audit
- Every A2UI user action goes back to the agent as a structured event. Log each one to SQLite: timestamp, user (hardcoded demo user is fine), case ID, section, action, before/after text (store a diff for edits), reason/instruction text, and the model name + prompt version used for any generation.
- Add an `/audit/{case_id}` endpoint and an "Export audit trail" button (JSON).

## Security / guardrails to demonstrate
- The frontend renders **only** catalog components. Add a test that sends a message with an unknown component type and asserts that it is rejected or ignored safely and an error is logged.
- No raw HTML from the model is rendered. Narrative text renders as plain text or safe Markdown only.
- Validate every inbound user-action payload server-side (schema, case/section ownership).

## Workflow (follow this order)
1. Read the A2UI spec, the docs and the closest sample (ADK + React). Write `DECISIONS.md` covering the pinned versions, the message types you'll use, and how actions flow back.
2. Propose a short plan (folders, components, tasks) and **wait for my approval** before coding.
3. Build it as vertical slices, each one running end to end before you start the next:
   1. Seed data + `get_case` + case header surface.
   2. One section card (Who) with Approve + audit log.
   3. All sections, evidence chips, validator.
   4. Edit / Regenerate / Reject flows with incremental updates.
   5. Assemble + export, audit export, Docker, README.
4. Keep the code minimal: no abstractions or config nobody asked for.

## Tests and acceptance criteria
- pytest: validator (supported, unsupported, wrong amount, missing ID), tools, audit logging, action-payload validation.
- Frontend: unknown-component rejection, the Approve flow updates the progress indicator.
- One e2e test (Playwright) of the full demo script below, in mock mode.
- `docker compose up` and then the demo script works on a clean machine.

## Demo script (put it in README.md)
1. Open case 1 (structuring). The agent drafts all 7 sections.
2. Show one draft with an unsupported claim. Its Approve button is blocked.
3. Regenerate it with "only use cited deposits". It is now fully supported, so approve it.
4. Edit the Why section inline and approve it. The audit log shows the diff.
5. Approve the rest, then Assemble SAR and export the narrative + audit trail.
6. Close with the architecture slide: the agent sends JSON from an approved catalog, rendered natively in React.

## Deliverables
The repo with `agent/`, `web/`, `data/seed/`, `docker-compose.yml`, `Makefile`, `README.md` (setup, demo script, architecture diagram in Mermaid), `DECISIONS.md`, and the tests.
