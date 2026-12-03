.PHONY: dev test e2e

# Backend (A2A agent, :10002, override with PORT) and frontend (Vite, :5180) together; Ctrl+C stops both.
dev:
	trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run python -m sar.server) & \
	(cd frontend && npm run dev) & \
	wait

# Backend pytest + frontend Vitest.
test:
	cd backend && uv run pytest -q
	cd frontend && npm test

# Playwright demo script (starts its own backend on :10015 with a temp DB, and Vite on :5184).
e2e:
	cd frontend && npm run e2e
