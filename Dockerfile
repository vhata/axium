# Retain this exact built image for a retained world. Rebuilding a different
# Python or Axium implementation may deliberately fail identity verification.
FROM ghcr.io/astral-sh/uv:0.12.17 AS uv
FROM python:3.12.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
COPY packages/ packages/
RUN uv sync --locked --all-packages --no-dev --no-editable \
    && groupadd --gid 10001 axium \
    && useradd --uid 10001 --gid 10001 --no-create-home axium \
    && mkdir /data \
    && chown axium:axium /data
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10001:10001
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=2).close()"]
STOPSIGNAL SIGTERM
ENTRYPOINT ["python", "-m", "axium_server"]
CMD ["serve", "--data-dir", "/data", "--host", "0.0.0.0", "--port", "8000"]
