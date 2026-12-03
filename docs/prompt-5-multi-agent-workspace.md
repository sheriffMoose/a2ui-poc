# Build a POC: Multi-Agent AML Investigator Workspace with A2UI + A2A

## Your role and the goal
You are a senior full-stack engineer building a proof of concept for the AML investigations platform at a large bank.
The goal is to show that **several independent, specialized agents** (screening, KYC, adverse media, and a host orchestrator) can each contribute their own interactive UI to **one investigator workspace**:
- the agents talk to each other over the **A2A protocol**
- their UI arrives as declarative **A2UI** messages
- a React host renders that UI natively from an approved component catalog
- the catalog includes **one custom component** (a counterparty network graph) to show the catalog can be extended safely.

The POC must prove:
1. **Composability:** separately built and deployed agents produce one coherent screen.
2. **Safety:** remote agents send UI as data restricted to the host's catalog, never code.
3. **Resilience:** one agent failing degrades one panel, not the whole workspace.
4. **Auditability:** every investigator action is routed to the agent that owns it and logged.

## Hard constraints
- **Synthetic data only.** Fake people, companies, list entries, news articles and transactions. No real names, real sanctions-list entries or real bank names. Put a visible "SYNTHETIC DATA – POC" banner in the UI.
- **On-prem friendly.** No Google Cloud dependency. Each agent's LLM is configurable through env vars, using ADK's LiteLLM wrapper so it can point to a local OpenAI-compatible endpoint, with Gemini as an optional dev fallback.
- **Mock-LLM mode** (`LLM_MODE=mock`): deterministic responses so the full demo runs offline and in CI.
- **Don't invent the protocols.** Before coding, read:
  - the A2UI repo https://github.com/google/A2UI: the spec (latest stable, v1.0 at the time of writing), the `samples/`, `catalogs/` and the docs on custom catalogs and catalog negotiation
  - the A2A protocol spec and the Python A2A SDK
  - ADK's A2A docs (exposing an agent over A2A, and consuming a remote A2A agent)

  Pin all versions. Use the exact message types, catalog/negotiation mechanism and A2A agent-card format the docs define. If the docs and this prompt disagree, the docs win; record it in `DECISIONS.md`.

## Stack
- **Agents:** Python 3.13, Google ADK, `a2ui-agent-sdk`, `a2ui-adk`, `a2ui-a2a`. Each agent is its own service with its own A2A agent card.
- **Frontend:** React (latest) + TypeScript with Vite, `@a2ui/react`, plus a custom catalog extension.
- **Graph component:** Cytoscape.js (one dependency, no wrappers).
- **Storage:** SQLite for the case data and the audit log, read through the agents' tools.
- **Tooling:** `uv`, `npm`, ruff, prettier, pytest, Vitest + React Testing Library, Playwright.
- `docker compose up` runs 4 agent services + the web app. `make dev` runs them locally.

## Agents
1. **`orchestrator`** (the host's backend agent): receives "open case X", calls the three specialists over A2A **in parallel**, and passes their A2UI output to the frontend. Each specialist owns its own surface/panel. The orchestrator also renders the **Case Summary** surface and a final **Disposition** surface (Escalate to SAR / Close – no concern / Request more info, with a mandatory reason).
2. **`screening_agent`:** name screening against a synthetic watchlist using fuzzy matching (rapidfuzz). It renders a **hit-adjudication panel**: customer vs list entity side by side, match score, differing fields highlighted, and buttons for True match / False match / Needs info, each requiring a reason.
3. **`kyc_agent`:** renders a **KYC profile panel**: identity, occupation, expected vs actual activity (expected-vs-actual computed in Python), risk rating, and the KYC refresh date. It has an action to "Flag KYC refresh needed".
4. **`adverse_media_agent`:** searches a synthetic local news corpus (JSON files with fake articles). It renders an **article list** with a relevance score, an LLM summary, and per-article Relevant / Not relevant buttons.

The orchestrator also exposes `get_counterparties(case_id)`. It renders the **custom `CounterpartyNetwork` component**: the subject at the center, counterparties as nodes, edges weighted by total amount, and nodes colored by risk (counterparties that hit screening are highlighted red). Clicking a node sends a user action that opens that counterparty's transactions in a table.

## Custom catalog component (`CounterpartyNetwork`)
- Define it the way the A2UI docs prescribe for custom catalogs: schema + React implementation, and use the `a2ui_cli` codegen if the docs recommend it.
- Props: nodes (id, label, type, riskLevel) and edges (source, target, totalAmount, txnCount), all bound to the data model.
- The orchestrator advertises / negotiates the catalog as the spec describes. Agents that don't know the component never send it.

## Routing, resilience, audit
- Every user action carries enough context (surface/panel ID) for the host to route it to the **owning agent**. Document how this works in `DECISIONS.md`.
- Each specialist call has a timeout. If an agent is down or times out, its panel shows a clear error card with a **Retry** action, and the other panels still load. Demo this by stopping one container.
- Panels stream in independently. Show loading skeletons until each agent's first render arrives.
- Log every action to an SQLite audit table: timestamp, user, case, owning agent, action, payload, and reason. Add a JSON "Export audit trail" button.
- Final disposition is blocked until every screening hit has been adjudicated.

## Security / guardrails to demonstrate
- A test where a "rogue" specialist sends an unknown component type or tries to write to another agent's surface. The host rejects the message and logs it.
- No raw HTML from any agent is rendered.
- Every inbound action payload is validated server-side. An A2A call goes only to agents listed in a static allowlist of agent-card URLs.

## Seed data
3 synthetic cases:
1. **Clean case:** a screening false positive (common name), no media. It should close as no concern.
2. **Sanctions-adjacent:** one counterparty fuzzy-matches a synthetic watchlist entity, plus 2 relevant fake news articles. It should be escalated.
3. **Mixed:** a KYC mismatch (expected activity far below actual) and irrelevant media hits. It should be "request more info".

## Workflow (follow this order)
1. Read the A2UI, A2A and ADK-A2A docs and samples. Write `DECISIONS.md` covering the pinned versions, message types, the catalog-negotiation approach, surface ownership and action routing.
2. Propose a short plan (services, ports, folders, tasks) and **wait for my approval** before coding.
3. Build it as vertical slices, each running end to end before the next:
   1. Orchestrator + `kyc_agent` over A2A, one panel rendered.
   2. Add `screening_agent` with adjudication actions routed back to it, plus the audit log.
   3. Add `adverse_media_agent`, parallel fan-out, loading skeletons, timeout/error/retry.
   4. The `CounterpartyNetwork` custom component + node-click drill-down.
   5. Disposition flow, the rogue-agent test, Docker compose, README.
4. Keep the code minimal: no abstractions, plugin systems or config nobody asked for.

## Tests and acceptance criteria
- pytest: fuzzy matching thresholds, expected-vs-actual calculation, action routing, payload validation, audit writes, the agent allowlist.
- Frontend: the custom component renders from a data-model update; unknown components are rejected.
- Playwright e2e in mock mode: the full demo script, including the agent-down scenario.
- `docker compose up` and then the demo script works on a clean machine.

## Demo script (put it in README.md)
1. Open case 2. Four panels stream in independently.
2. In the network graph, a red counterparty node matches the screening hit. Click it to see its transactions.
3. Adjudicate the screening hit as a True match (with a reason). The action routes to `screening_agent` and appears in the audit log.
4. Mark the 2 articles as Relevant, then Escalate to SAR. Disposition is now unblocked.
5. Run `docker compose stop adverse_media_agent` and open case 3. That panel shows an error card with Retry while the others work. Restart the agent and click Retry.
6. Export the audit trail. Close with the architecture diagram: 4 independent agents, A2A between them, A2UI to one native React host, and a catalog that is the security boundary.

## Deliverables
A monorepo with `agents/orchestrator`, `agents/screening`, `agents/kyc`, `agents/adverse_media`, `web/`, `data/seed/`, `docker-compose.yml`, `Makefile`, `README.md` (setup, ports, demo script, Mermaid architecture + sequence diagrams), `DECISIONS.md`, and the tests.
