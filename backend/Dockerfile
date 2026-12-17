# syntax=docker/dockerfile:1

# --- Stage 1: build a venv with all Python deps -----------------------------
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# tokenizers/sentence-transformers/chromadb mostly ship prebuilt wheels, but
# build-essential covers the rare sdist-only fallback on a given platform.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.lock .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --require-hashes --only-binary=:all: -r requirements.lock

# --- Stage 2: runtime image ---------------------------------------------------
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    HF_HOME=/opt/huggingface

WORKDIR /app

# curl is only used by the container HEALTHCHECK below. The libpango/libcairo/
# libgdk-pixbuf/libffi set is WeasyPrint's native dependency for HTML->PDF
# rendering (boarding-pass delivery PDFs) — unlike macOS/Homebrew, apt installs
# these to the standard linker search path, so no DYLD_* shim is needed here.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        libpango-1.0-0 \
        libpangocairo-1.0-0 \
        libpangoft2-1.0-0 \
        libgdk-pixbuf-2.0-0 \
        libcairo2 \
        libffi8 \
        shared-mime-info \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 appuser \
    && mkdir -p /app "$HF_HOME" \
    && chown -R appuser:appuser /app "$HF_HOME"

COPY --from=builder /opt/venv /opt/venv
USER appuser

# Pre-download the pinned HuggingFace embedding model in its own cached layer
# so backend code or RAG doc edits never re-download weights from HuggingFace.
RUN python -c 'from langchain_huggingface import HuggingFaceEmbeddings; HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2", model_kwargs={"device": "cpu", "revision": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"})'

# Build the local RAG vector store before copying the rest of `app/` so ordinary
# backend code changes reuse the cached Chroma store instead of re-embedding.
COPY --chown=appuser:appuser app/__init__.py ./app/__init__.py
COPY --chown=appuser:appuser app/rag ./app/rag
RUN python -m app.rag.ingest

COPY --chown=appuser:appuser alembic.ini ./
COPY --chown=appuser:appuser --chmod=755 entrypoint.sh ./
COPY --chown=appuser:appuser alembic ./alembic
COPY --chown=appuser:appuser app ./app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# The entrypoint bootstraps the DB schema (API container only; the worker sets
# ALEMBIC_SKIP=1) then execs the CMD. API default below; the worker overrides
# CMD with `arq app.queue.worker.WorkerSettings`.
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
