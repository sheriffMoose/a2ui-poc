.PHONY: dev dev-agents agent test e2e up

# Recipes run in sh (Git Bash on Windows). `uv run python -m ...`, not the .exe launchers
# (pytest.exe, uvicorn.exe), which App Control blocks on the study machine.

# All agents in one process (main.py, :8000, override with PORT) and Vite (:5180); Ctrl+C stops both.
dev:
	trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run python main.py) & \
	(cd frontend && npm run dev) & \
	wait

# Prompt 5 with one process per agent: orchestrator :10100, screening :10101, kyc :10102 + Vite
# (:5180); Ctrl+C stops them. adverse_media (:10103) runs in a second terminal with `make agent`,
# so the agent-down demo is Ctrl+C there, and `make agent` again to bring it back.
dev-agents:
	trap 'kill 0' INT TERM EXIT; \
	for a in orchestrator screening kyc; do \
	  (cd backend && uv run python -m app.aml.$$a) & \
	done; \
	(cd frontend && VITE_ORCHESTRATOR_URL=http://localhost:10100 npm run dev) & \
	wait

AGENT ?= adverse_media

# One standalone agent in the foreground (default adverse_media; `make agent AGENT=kyc`).
agent:
	cd backend && uv run python -m app.aml.$(AGENT)

# Backend pytest + frontend Vitest.
test:
	cd backend && uv run python -m pytest -q
	cd frontend && npm test

# Playwright, mock mode: prompt-4 demo (main.py on :10015, Vite :5184) and the prompt-5 workspace
# demo (four standalone agents on :10190-10193, Vite :5203). Own ports and temp DBs.
e2e:
	cd frontend && npm run e2e

# Docker: every agent in its own container (see docker-compose.yml); web on :5180.
up:
	docker compose up --build
