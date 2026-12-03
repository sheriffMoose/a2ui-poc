.PHONY: dev test e2e

# All agents in one process (main.py, :8000, override with PORT) and Vite (:5180); Ctrl+C stops both.
dev:
	trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run python main.py) & \
	(cd frontend && npm run dev) & \
	wait

# Backend pytest + frontend Vitest.
test:
	cd backend && uv run pytest -q
	cd frontend && npm test

# Playwright demo script (starts its own main.py backend on :10015 with a temp DB, and Vite on :5184).
e2e:
	cd frontend && npm run e2e
