# OwnIt as a public website. See docs/DEPLOY.md. On your own computer, use start.cmd instead.
FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements-public.txt ./
RUN pip install --no-cache-dir -r requirements-public.txt
COPY backend/ownit ./backend/ownit
COPY fixtures/demo_rag ./fixtures/demo_rag
COPY --from=web /web/dist ./frontend/dist
RUN useradd --create-home ownit && mkdir data && chown ownit data
USER ownit
ENV PYTHONPATH=/app/backend PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OWNIT_PUBLIC=1
CMD ["python", "-m", "ownit"]
