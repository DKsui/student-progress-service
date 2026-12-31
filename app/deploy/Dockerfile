FROM node:26.15.1-bookworm-slim AS frontend
WORKDIR /build/app
COPY app/package.json app/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY app/index.html app/tsconfig.json app/vite.config.ts ./
COPY app/src ./src
COPY app/public ./public
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KONTUR_ENV=production KONTUR_DATA_DIR=/data KONTUR_DEMO=0
WORKDIR /opt/kontur
COPY LICENSE ./LICENSE
COPY app/backend/requirements.txt ./app/backend/requirements.txt
RUN pip install --no-cache-dir -r app/backend/requirements.txt \
    && groupadd --gid 10001 kontur \
    && useradd --uid 10001 --gid kontur --no-create-home --shell /usr/sbin/nologin kontur \
    && mkdir /data /backups && chmod 700 /data /backups && chown kontur:kontur /data /backups
COPY src ./src
COPY app/backend ./app/backend
COPY app/deploy/start.sh ./app/deploy/start.sh
COPY app/scripts/backup.py ./app/scripts/backup.py
COPY --from=frontend /build/app/dist ./app/dist
RUN chmod 755 ./app/deploy/start.sh
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["/opt/kontur/app/deploy/start.sh"]
