FROM node:22-alpine AS frontend
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build -- --outDir /spa

FROM python:3.13-slim AS wheels
RUN apt-get update && apt-get install -y --no-install-recommends build-essential pkg-config default-libmysqlclient-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /wheelhouse
COPY requirements.txt .
RUN pip wheel --no-cache-dir -r requirements.txt --wheel-dir /wheelhouse

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libmariadb3 && rm -rf /var/lib/apt/lists/* \
    && adduser --system --group --home /site shiji
WORKDIR /site
COPY --from=wheels /wheelhouse /tmp/wheels
RUN pip install --no-cache-dir --no-index --find-links=/tmp/wheels -r /tmp/wheels/requirements.txt && rm -rf /tmp/wheels
COPY --chown=shiji:shiji manage.py ./
COPY --chown=shiji:shiji campus_market ./campus_market
COPY --chown=shiji:shiji market ./market
COPY --chown=shiji:shiji templates ./templates
COPY --chown=shiji:shiji static ./static
COPY --chown=shiji:shiji ops ./ops
COPY --chown=shiji:shiji --from=frontend /spa/ ./static/spa/
RUN mkdir -p media staticfiles /tmp/prometheus && chown shiji:shiji media staticfiles /tmp/prometheus
USER shiji
EXPOSE 8000
CMD ["sh", "/site/ops/web.sh"]
