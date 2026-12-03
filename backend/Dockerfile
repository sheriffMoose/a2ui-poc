FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY main.py ./
COPY app ./app
COPY data ./data
# Listen on all interfaces inside the container; a fresh SQLite file per container. The venv's
# python on PATH, so compose can run `python -m app.aml.<agent>` per service.
ENV HOST=0.0.0.0 PORT=8000 LLM_MODE=mock SAR_DB=/app/sar.db PATH=/app/.venv/bin:$PATH
EXPOSE 8000
# Every agent in one process (main.py); docker-compose.yml runs one agent per service instead.
CMD ["uv", "run", "--frozen", "--no-dev", "python", "main.py"]
