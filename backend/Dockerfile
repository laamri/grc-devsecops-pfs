FROM python:3.11-alpine3.25@sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586 AS base
# Packaging tools belong to the disposable builder, not the runtime.
COPY backend/toolchain.lock /tmp/toolchain.lock
RUN python -m pip install --no-cache-dir --no-compile --require-hashes -r /tmp/toolchain.lock

FROM base AS builder
WORKDIR /build
COPY backend/requirements.lock ./requirements.lock
RUN python -m venv --without-pip /opt/venv \
    && python -m pip --python /opt/venv install --no-cache-dir --no-compile --require-hashes -r requirements.lock \
    && find /opt/venv -type d -name __pycache__ -exec rm -rf {} +

FROM python:3.11-alpine3.25@sha256:66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586 AS runtime
RUN apk upgrade --no-cache
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# Remove the actual unused installers (including ensurepip's bundled wheels),
# not just their metadata. The application and OS metadata remain scannable.
RUN python -m pip uninstall --yes pip setuptools wheel packaging \
    && rm -rf /usr/local/lib/python3.11/ensurepip \
    && addgroup -g 10001 app && adduser -D -H -u 10001 -G app app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY auth_service/main.py /app/auth_service/main.py
COPY task_service/main.py /app/task_service/main.py
USER 10001:10001
EXPOSE 8001 8002
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8001')+'/health',timeout=2)"
CMD ["uvicorn", "auth_service.main:app", "--host", "0.0.0.0", "--port", "8001"]
