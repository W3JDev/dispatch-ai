# DispatchAI — Dockerfile
# Python 3.11 slim, minimal image size

FROM python:3.11-slim AS base

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ── Dependencies layer (cached unless requirements.txt changes) ──
FROM base AS deps

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ── Application layer ──
FROM deps AS app

# Copy source
COPY . .

# Don't run as root in production
RUN addgroup --system --gid 1001 dispatch && \
    adduser --system --uid 1001 --ingroup dispatch dispatch && \
    chown -R dispatch:dispatch /app

USER dispatch

# Expose the application port
EXPOSE 8000

# Health check — Railway also has healthcheckPath in railway.toml
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Start the application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
