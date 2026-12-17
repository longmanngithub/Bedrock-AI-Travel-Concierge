# syntax=docker/dockerfile:1

# --- Stage 1: install deps ---------------------------------------------------
FROM node:24-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --prefer-offline --no-audit --no-fund

# --- Stage 2: build -----------------------------------------------------------
FROM deps AS builder
ENV NEXT_TELEMETRY_DISABLED=1

# Baked into the client bundle at build time (Next.js public env vars are
# resolved at build, not at container start) — override via --build-arg.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

COPY . .

RUN --mount=type=cache,target=/app/.next/cache \
    npm run build

# --- Stage 3: runtime -----------------------------------------------------
FROM node:24-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=5173 \
    HOSTNAME=0.0.0.0

# Pre-create `/app/.next/cache` owned by `node` in a cached base layer so
# runtime writes succeed without a post-copy `chown -R` layer.
RUN mkdir -p /app/.next/cache && chown -R node:node /app

# `output: "standalone"` (next.config.mjs) traces only the deps actually used
# into .next/standalone, so the runtime image ships no node_modules.
COPY --chown=node:node --from=builder /app/public ./public
COPY --chown=node:node --from=builder /app/.next/standalone ./
COPY --chown=node:node --from=builder /app/.next/static ./.next/static

# node:24-slim already ships a uid-1000 "node" user — reuse it instead of
# useradd'ing a new one (which collides on that uid).
USER node
EXPOSE 5173

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --start-interval=2s --retries=3 \
    CMD node -e "fetch('http://localhost:5173').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "server.js"]
