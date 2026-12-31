#!/bin/sh
set -eu
umask 077
cd /opt/kontur
python app/backend/manage.py migrate --noinput
python app/backend/manage.py init_app
python app/backend/manage.py check --deploy --fail-level ERROR
exec gunicorn --chdir app/backend config.wsgi:application \
  --bind 0.0.0.0:8000 --workers 1 --threads 4 --timeout 60 \
  --max-requests 2000 --max-requests-jitter 200 --worker-tmp-dir /tmp \
  --access-logfile /dev/null --error-logfile - --capture-output
