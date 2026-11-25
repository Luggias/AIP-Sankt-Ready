#!/usr/bin/env bash
# Run this yourself, in your own terminal: it handles personal credentials (NFR-5).
#
#   infra/set-secrets.sh           all steps below
#   infra/set-secrets.sh bedrock   only step 3 (the Bedrock key for the CV upload)
#
# 1. GitHub token for the container registry (GHCR). Create a *classic* token at
#    https://github.com/settings/tokens/new with the scopes "read:packages" and
#    "write:packages" (write is only needed to push the first image from your Mac).
#    The token is stored as a Container App secret, so Azure can pull private images,
#    and used for "docker login ghcr.io" on this Mac.
# 2. Brevo API key: taken from BREVO_API_KEY in your .env (or asked for), stored as a
#    Container App secret; the app then sends real e-mails.
# 3. Bedrock API key for the CV upload (from CS 2): taken from AWS_BEARER_TOKEN_BEDROCK in your
#    .env (or asked for; empty = skip). BEDROCK_REGION and CV_MODEL keep the defaults in the code.
#
# Nothing is printed or written to a file in this repository.
set -euo pipefail

RG=rg-sanktready
APP=ca-sanktready
ROOT=$(cd "$(dirname "$0")/.." && pwd)

# Values go through files ("@path", read by the Azure CLI), never on the command line, where
# `ps` could read them (review of package C).
TMP=$(mktemp -d)  # mode 700
trap 'rm -rf "$TMP"' EXIT
as_file() { printf '%s' "$2" > "$TMP/$1"; printf '@%s' "$TMP/$1"; }

# Same as python-dotenv: optional quotes around the value are not part of it.
from_env() {
  grep -E "^$1=" "$ROOT/.env" 2>/dev/null | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//" || true
}

if [ "${1:-}" != bedrock ]; then
gh_user=$(gh api user --jq .login 2>/dev/null || true)
read -rp "GitHub user [${gh_user}]: " input
gh_user=${input:-$gh_user}

read -rsp "GitHub token (classic, read:packages + write:packages): " gh_token
echo
printf '%s' "$gh_token" | docker login ghcr.io -u "$gh_user" --password-stdin
az containerapp registry set -g $RG -n $APP --server ghcr.io \
  --username "$gh_user" --password "$(as_file gh-token "$gh_token")" -o none
echo "Registry ghcr.io set on $APP."

brevo_key=$(from_env BREVO_API_KEY)
if [ -z "$brevo_key" ]; then
  read -rsp "Brevo API key: " brevo_key
  echo
fi
read -rp "Reply-to address for e-mails (a mailbox someone reads, empty = none): " reply_to

az containerapp secret set -g $RG -n $APP \
  --secrets "$(as_file brevo "brevo-api-key=$brevo_key")" -o none
az containerapp update -g $RG -n $APP -o none --set-env-vars \
  MAIL_BACKEND=brevo BREVO_API_KEY=secretref:brevo-api-key "MAIL_REPLY_TO=$reply_to"
echo "Brevo key set on $APP (MAIL_BACKEND=brevo)."
fi

bedrock_key=$(from_env AWS_BEARER_TOKEN_BEDROCK)
if [ -z "$bedrock_key" ]; then
  read -rsp "Bedrock API key for the CV upload (empty = skip): " bedrock_key
  echo
fi
if [ -n "$bedrock_key" ]; then
  az containerapp secret set -g $RG -n $APP \
    --secrets "$(as_file bedrock "aws-bearer-token-bedrock=$bedrock_key")" -o none
  az containerapp update -g $RG -n $APP -o none --set-env-vars \
    AWS_BEARER_TOKEN_BEDROCK=secretref:aws-bearer-token-bedrock
  echo "Bedrock key set on $APP (CV upload reads CVs)."
fi
echo "Done. Next: deploy an image (docs/runbook.md, \"Deployment\")."
