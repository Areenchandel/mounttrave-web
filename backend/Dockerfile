# One image for the API, the worker and the migrate job (only the command differs).
FROM python:3.13-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
RUN python -m venv --without-pip /venv && pip --python /venv/bin/python install -r requirements.txt

FROM python:3.13-slim
ENV PATH=/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
# WebSocket messages are tiny: refuse big ones, and skip compression, which costs memory for every open socket.
ENV UVICORN_WS_MAX_SIZE=4096 UVICORN_WS_PER_MESSAGE_DEFLATE=false
# Nothing installs packages at runtime, so pip (and the old libraries bundled inside it) is left out.
RUN pip uninstall -y pip && useradd --uid 10001 --create-home --shell /usr/sbin/nologin app
WORKDIR /srv
COPY --from=build /venv /venv
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app app ./app
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz',timeout=2)"
# MIGRATE_ON_START=true runs migrations + seed first, for hosts without a release step (Render free).
# $PORT lets Render/Koyeb/Fly inject their port.
CMD ["sh", "-c", "if [ \"$MIGRATE_ON_START\" = true ]; then alembic upgrade head && python -m app.seed || exit 1; fi; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
