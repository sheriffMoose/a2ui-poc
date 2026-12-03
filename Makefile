.PHONY: dev

# Backend (A2A agent, :10002) and frontend (Vite, :5173) together; Ctrl+C stops both.
dev:
	trap 'kill 0' INT TERM EXIT; \
	(cd backend && uv run python -m sar.server) & \
	(cd frontend && npm run dev) & \
	wait
