# ── Build stage ──────────────────────────────────────────────────────────────
FROM python:3.12-slim AS builder
WORKDIR /build

# System deps for trafilatura, lxml, WeasyPrint (optional), and Pillow not:libgdk-pixbuf2.0-0
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ libxml2-dev libxslt1-dev libffi-dev libcairo2 libpango-1.0-0 \
    libpangocairo-1.0-0 libgdk-pixbuf-xlib-2.0-0  \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY kompyla/ kompyla/

# Install with optional pdf + all search backends; no dev extras
# pydantic-settings is declared in pyproject.toml and installed here automatically
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir ".[pdf,search]"

# Bundle the example KB — copy after pip install to avoid busting the layer cache
# when only example content changes. pre-run init_index.py so the SQLite index is
# already populated when the image starts (no LLM or network required).
COPY examples/ examples/
RUN python examples/python-packaging/init_index.py


# ── Runtime stage ─────────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

# Runtime system libs only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 libxslt1.1 libffi8 libcairo2 libpango-1.0-0 \
    libpangocairo-1.0-0 libgdk-pixbuf-xlib-2.0-0  \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy installed packages and source from builder
COPY --from=builder /usr/local/lib/python3.12 /usr/local/lib/python3.12
COPY --from=builder /usr/local/bin/kompyla    /usr/local/bin/kompyla
COPY --from=builder /usr/local/bin/streamlit  /usr/local/bin/streamlit
COPY --from=builder /build/kompyla            /app/kompyla
# Examples include a pre-built SQLite index (relative paths) so they work from
# any mount point. Used by the `example` Compose profile.
COPY --from=builder /build/examples           /app/examples

# KB is mounted at runtime — /kb is the default mount point
VOLUME ["/kb"]

# Streamlit port
EXPOSE 8501

# Environment
ENV KOMPYLA_KB=/kb \
    PYTHONUNBUFFERED=1

# Default: launch the Streamlit UI
CMD ["streamlit", "run", "/app/kompyla/ui/app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--server.fileWatcherType=none", \
     "--browser.gatherUsageStats=false"]
