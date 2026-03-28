# Stage 1: Builder — Python + MkDocs environment
FROM python:3.11-slim AS builder

WORKDIR /app

# Install git (needed for repo sync operations)
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY mkdocs.yml .
COPY repos.yaml .
COPY overrides/ ./overrides/
COPY docs/ ./docs/

# Stage 2: Production image — runs the webhook receiver service
FROM builder AS webhook-receiver

EXPOSE 8001

CMD ["uvicorn", "src.webhook.main:app", "--host", "0.0.0.0", "--port", "8001"]

# Stage 3: Site server — nginx serving pre-built static files
FROM nginx:1.27-alpine AS site-server

# Remove default nginx content
RUN rm -rf /usr/share/nginx/html/*

# Copy nginx configuration
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf

# The site content is mounted at runtime via a PersistentVolume.
# nginx reads from /site/current (the atomic symlink target).
EXPOSE 80
