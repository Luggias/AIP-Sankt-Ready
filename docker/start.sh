#!/bin/sh
# Container start: bring the database to the newest schema, then serve.
set -eu

alembic upgrade head

# No --proxy-headers: with --forwarded-allow-ips="*" uvicorn would take the client IP from the
# leftmost X-Forwarded-For entry, which any client can fake (review of package C). The app
# reads the trusted entry itself (app/services/rate_limit.py, TRUSTED_PROXY_HOPS), and links
# and cookies use APP_BASE_URL, so nothing needs the scheme from the proxy.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-server-header
