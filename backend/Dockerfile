FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY sar ./sar
COPY data ./data
# Listen on all interfaces inside the container; a fresh SQLite file per container.
ENV HOST=0.0.0.0 PORT=10002 LLM_MODE=mock SAR_DB=/app/sar.db
EXPOSE 10002
CMD ["uv", "run", "--frozen", "--no-dev", "python", "-m", "sar.server"]
