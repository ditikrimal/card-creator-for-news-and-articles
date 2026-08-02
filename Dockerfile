# News Thumbnail Studio -- single image, single process.
#
# The app needs Node to build the studio and Python to render, so the frontend
# is built in a throwaway stage and only its output is carried forward.

# --------------------------------------------------------------- build the UI
FROM node:22-slim AS web

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build


# ------------------------------------------------------------------- runtime
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    NTS_DEBUG=0 \
    NTS_FRONTEND_DIST=/app/frontend/dist

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/
COPY --from=web /build/dist ./frontend/dist

WORKDIR /app/backend

# Static font instances are generated rather than committed: the variable-font
# originals are a third of the size and this keeps the two in sync.
RUN python scripts/build_fonts.py

# Fail the build -- not production -- if Devanagari cannot shape, a brand logo
# is missing, or any template fails to render. Those are content failures that
# a health check would happily report as "ok".
RUN python scripts/verify_runtime.py

EXPOSE 8000

# Render (and most platforms) inject $PORT.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
