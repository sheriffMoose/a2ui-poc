FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY main.py ./
COPY app ./app
COPY data ./data
# Listen on all interfaces inside the container; a fresh SQLite file per container.
ENV HOST=0.0.0.0 PORT=8000 LLM_MODE=mock SAR_DB=/app/sar.db
EXPOSE 8000
# Every agent in one process (main.py); compose can run one agent per service instead with
# `command: uv run --frozen --no-dev python -m app.aml.<agent>` and its own PORT.
CMD ["uv", "run", "--frozen", "--no-dev", "python", "main.py"]
