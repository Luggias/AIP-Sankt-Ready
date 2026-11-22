#!/usr/bin/env bash
# Sankt Ready on Azure for Students (ADR-0002, docs/runbook.md). Everything in switzerlandnorth.
#
# Steps, each one safe to look at before running:
#   infra/azure-setup.sh base        resource group, Log Analytics (0.1 GB/day cap), environment
#   infra/azure-setup.sh core        Postgres B1ms (free grant) + Container App + tick job
#   infra/azure-setup.sh deploy-id   managed identity that GitHub Actions uses via OIDC
#   infra/azure-setup.sh budget      budget alerts at 20 $ and 50 $
#   infra/set-secrets.sh             (run by a person) GHCR token and Brevo key
#
# Generated passwords and keys go straight into Container App secrets and are never printed.
set -euo pipefail

RG=rg-sanktready
LOC=switzerlandnorth
LOGS=log-sanktready
ENV_NAME=cae-sanktready
PG=psql-sanktready
DB=sanktready
APP=ca-sanktready
JOB=job-sanktready-tick
DEPLOY_ID=id-sanktready-deploy
REPO=Luggias/AIP-Sankt-Ready
BUDGET_MAIL=${BUDGET_MAIL:-thierry.suhner@student.unisg.ch}

secret() { openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-40; }

base() {
  az group create -n $RG -l $LOC --tags project=sankt-ready course=aip-hsg -o none
  az monitor log-analytics workspace create -g $RG -n $LOGS -l $LOC --retention-time 30 -o none
  # Cost rule: at most 0.1 GB of logs per day.
  az monitor log-analytics workspace update -g $RG -n $LOGS --quota 0.1 -o none
  local ws_id ws_key
  ws_id=$(az monitor log-analytics workspace show -g $RG -n $LOGS --query customerId -o tsv)
  ws_key=$(az monitor log-analytics workspace get-shared-keys -g $RG -n $LOGS --query primarySharedKey -o tsv)
  az containerapp env create -g $RG -n $ENV_NAME -l $LOC \
    --logs-workspace-id "$ws_id" --logs-workspace-key "$ws_key" -o none
}

core() {
  local pg_password secret_key tick_secret database_url fqdn
  pg_password=$(secret)
  secret_key=$(secret)
  tick_secret=$(secret)

  # Cost rules (plan, package C): one B1ms server, 32 GiB fixed, no autogrow, no HA,
  # no geo-redundant backup. "0.0.0.0" opens the firewall for Azure services only.
  # A fixed zone: without one, Azure answered "SkuNotAvailable" on 22.11.2026 although B1ms
  # is offered in all three zones; try PG_ZONE=2 or 3 if zone 1 has no capacity.
  az postgres flexible-server create -g $RG -n $PG -l $LOC \
    --tier Burstable --sku-name Standard_B1ms --version 16 --zone "${PG_ZONE:-1}" \
    --storage-size 32 --storage-auto-grow Disabled \
    --zonal-resiliency Disabled --geo-redundant-backup Disabled --backup-retention 7 \
    --admin-user sanktadmin --admin-password "$pg_password" \
    --public-access 0.0.0.0 --yes -o none
  az postgres flexible-server db create -g $RG -s $PG -d $DB -o none
  database_url="postgresql+psycopg://sanktadmin:${pg_password}@${PG}.postgres.database.azure.com:5432/${DB}?sslmode=require"

  # Starts with a placeholder image; the real image follows after infra/set-secrets.sh.
  az containerapp create -g $RG -n $APP --environment $ENV_NAME \
    --image mcr.microsoft.com/k8se/quickstart:latest --target-port 80 --ingress external \
    --cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 2 \
    --secrets "database-url=$database_url" "secret-key=$secret_key" "tick-secret=$tick_secret" \
    --env-vars DATABASE_URL=secretref:database-url SECRET_KEY=secretref:secret-key \
      TICK_SECRET=secretref:tick-secret ENVIRONMENT=production TRUSTED_PROXY_HOPS=1 \
      MAIL_BACKEND=console \
    -o none
  fqdn=$(az containerapp show -g $RG -n $APP --query properties.configuration.ingress.fqdn -o tsv)
  az containerapp update -g $RG -n $APP --set-env-vars "APP_BASE_URL=https://$fqdn" -o none

  # FR-9, FR-12, FR-23, FR-30: every 10 minutes the job calls the tick route of the app.
  az containerapp job create -g $RG -n $JOB --environment $ENV_NAME \
    --trigger-type Schedule --cron-expression "*/10 * * * *" \
    --replica-timeout 120 --replica-retry-limit 0 --parallelism 1 --replica-completion-count 1 \
    --image curlimages/curl:8.11.1 --cpu 0.25 --memory 0.5Gi \
    --secrets "tick-secret=$tick_secret" --env-vars TICK_SECRET=secretref:tick-secret \
      "TICK_URL=https://$fqdn/internal/tick" \
    --command "/bin/sh" --args "-c" \
      'curl -fsS --max-time 90 -X POST -H "X-Tick-Secret: $TICK_SECRET" "$TICK_URL"' \
    -o none
  echo "App: https://$fqdn"
}

deploy_id() {
  # GitHub Actions logs in as this identity (OIDC): no password, no Entra app registration.
  local sub client_id principal_id
  sub=$(az account show --query id -o tsv)
  az identity create -g $RG -n $DEPLOY_ID -l $LOC -o none
  client_id=$(az identity show -g $RG -n $DEPLOY_ID --query clientId -o tsv)
  principal_id=$(az identity show -g $RG -n $DEPLOY_ID --query principalId -o tsv)
  az identity federated-credential create -g $RG --identity-name $DEPLOY_ID -n github-main \
    --issuer https://token.actions.githubusercontent.com \
    --subject "repo:${REPO}:ref:refs/heads/main" \
    --audiences api://AzureADTokenExchange -o none
  # Rights only inside the resource group.
  az role assignment create --assignee-object-id "$principal_id" \
    --assignee-principal-type ServicePrincipal --role Contributor \
    --scope "/subscriptions/$sub/resourceGroups/$RG" -o none
  echo "AZURE_CLIENT_ID=$client_id (goes into .github/workflows/deploy.yml, not secret)"
}

budget() {
  # 50 $ budget for the subscription; e-mails at 40 % (20 $) and 100 % (50 $) of actual cost.
  local sub
  sub=$(az account show --query id -o tsv)
  az rest --method put \
    --url "https://management.azure.com/subscriptions/$sub/providers/Microsoft.Consumption/budgets/sankt-ready?api-version=2023-05-01" \
    --body "{
      \"properties\": {
        \"category\": \"Cost\", \"amount\": 50, \"timeGrain\": \"Monthly\",
        \"timePeriod\": {\"startDate\": \"$(date +%Y-%m-01)T00:00:00Z\", \"endDate\": \"2027-06-30T00:00:00Z\"},
        \"notifications\": {
          \"actual20\": {\"enabled\": true, \"operator\": \"GreaterThanOrEqualTo\", \"threshold\": 40,
                         \"contactEmails\": [\"$BUDGET_MAIL\"]},
          \"actual50\": {\"enabled\": true, \"operator\": \"GreaterThanOrEqualTo\", \"threshold\": 100,
                         \"contactEmails\": [\"$BUDGET_MAIL\"]}
        }
      }
    }" -o none
}

case "${1:-}" in
  base) base ;;
  core) core ;;
  deploy-id) deploy_id ;;
  budget) budget ;;
  *) sed -n '2,12p' "$0"; exit 1 ;;
esac
