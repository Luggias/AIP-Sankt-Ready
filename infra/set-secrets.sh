#!/usr/bin/env bash
# Run this yourself, in your own terminal: it handles personal credentials (NFR-5).
#
#   infra/set-secrets.sh           all steps below
#   infra/set-secrets.sh bedrock   only step 3 (the Bedrock key for the CV upload)
#   infra/set-secrets.sh zoom      only step 4 (the Zoom keys for the video call)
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
# 4. Zoom Video SDK key and secret for the video call (ADR-0006): taken from ZOOM_SDK_KEY and
#    ZOOM_SDK_SECRET in your .env (or asked for; empty = skip). In the Zoom account, only Germany
#    and the Netherlands must be enabled (docs/runbook.md, "Videocall").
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

step=${1:-all}

if [ "$step" = all ]; then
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

if [ "$step" = all ] || [ "$step" = bedrock ]; then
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
fi

if [ "$step" = all ] || [ "$step" = zoom ]; then
zoom_key=$(from_env ZOOM_SDK_KEY)
zoom_secret=$(from_env ZOOM_SDK_SECRET)
if [ -z "$zoom_key" ] || [ -z "$zoom_secret" ]; then
  read -rsp "Zoom Video SDK key (empty = skip): " zoom_key
  echo
  read -rsp "Zoom Video SDK secret (empty = skip): " zoom_secret
  echo
fi
if [ -n "$zoom_key" ] && [ -n "$zoom_secret" ]; then
  az containerapp secret set -g $RG -n $APP \
    --secrets "$(as_file zoom-key "zoom-sdk-key=$zoom_key")" \
    "$(as_file zoom-secret "zoom-sdk-secret=$zoom_secret")" -o none
  az containerapp update -g $RG -n $APP -o none --set-env-vars \
    ZOOM_SDK_KEY=secretref:zoom-sdk-key ZOOM_SDK_SECRET=secretref:zoom-sdk-secret
  echo "Zoom keys set on $APP (the setup offers the video call)."
fi
fi
echo "Done. Next: deploy an image (docs/runbook.md, \"Deployment\")."
