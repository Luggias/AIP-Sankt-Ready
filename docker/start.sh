#!/bin/sh
# Container start: bring the database to the newest schema, then serve.
set -eu

alembic upgrade head

# --proxy-headers: behind the Azure ingress, so the scheme (https) is right.
# The client IP for rate limits comes from X-Forwarded-For in the app (TRUSTED_PROXY_HOPS).
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 \
  --proxy-headers --forwarded-allow-ips="*" --no-server-header
