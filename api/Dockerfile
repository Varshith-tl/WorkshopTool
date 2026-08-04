# The API and the content host ship as one image and differ only by APP_MODULE.
# They must still run as two services on two hostnames — the content host serves
# AI-authored HTML, and its isolation is the whole reason it exists.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# Dependencies resolve in their own layer, so a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

EXPOSE 8000

ENTRYPOINT ["sh", "docker-entrypoint.sh"]
