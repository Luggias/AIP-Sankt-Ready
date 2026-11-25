#!/usr/bin/env bash
# Run this yourself, in your own terminal: it handles a personal credential (NFR-5).
#
#   infra/set-bedrock-secret.sh
#
# Bedrock API key for the CV upload (CS 2, FR-19/20, PR #7; Session 2: Claude on Amazon Bedrock in
# an EU region). Taken from AWS_BEARER_TOKEN_BEDROCK in your .env (or asked for), stored as the
# Container App secret "aws-bedrock-token". It must be a Bedrock API key (one token), not an AWS
# access key ID and secret. The app reads it once the CV upload is merged and deployed.
#
# Nothing is printed or written to a file in this repository.
set -euo pipefail

RG=rg-sanktready
APP=ca-sanktready
REGION=eu-north-1  # Stockholm; the code accepts only EU regions
ROOT=$(cd "$(dirname "$0")/.." && pwd)

# Values go through files ("@path", read by the Azure CLI), never on the command line, where
# `ps` could read them (review of package C).
TMP=$(mktemp -d)  # mode 700
trap 'rm -rf "$TMP"' EXIT
as_file() { printf '%s' "$2" > "$TMP/$1"; printf '@%s' "$TMP/$1"; }

# Same as python-dotenv: optional quotes around the value are not part of it.
key=$(grep -E '^AWS_BEARER_TOKEN_BEDROCK=' "$ROOT/.env" 2>/dev/null | cut -d= -f2- \
  | sed -E "s/^[\"']//; s/[\"']\$//" || true)
if [ -z "$key" ]; then
  read -rsp "Bedrock API key: " key
  echo
fi
[ -n "$key" ] || { echo "No key given, nothing changed." >&2; exit 1; }

az containerapp secret set -g $RG -n $APP \
  --secrets "$(as_file bedrock "aws-bedrock-token=$key")" -o none
az containerapp update -g $RG -n $APP -o none --set-env-vars \
  AWS_BEARER_TOKEN_BEDROCK=secretref:aws-bedrock-token BEDROCK_REGION=$REGION
echo "Bedrock key set on $APP (BEDROCK_REGION=$REGION)."
echo "Set the 100 \$ budget alert in AWS (Budgets), not in the app (Session 2)."
