#!/usr/bin/env bash
# Sankt Ready on Azure for Students (ADR-0002, docs/runbook.md). Everything in polandcentral (EU).
#
# Why not switzerlandnorth: on 22.11.2026 Azure refused PostgreSQL there for this subscription
# ("SkuNotAvailable" for B1ms and B2s, in every zone, from the CLI and the portal). Of the regions
# the student policy allows, only polandcentral accepted B1ms (germanywestcentral: "location is
# restricted", francecentral: failed). App and database stay in one region: no latency and no
# cost for traffic between regions. NFR-5 allows Switzerland or the EU.
#
# Steps, each one safe to look at before running:
#   infra/azure-setup.sh base        resource group, Log Analytics (0.1 GB/day cap), environment
#   infra/azure-setup.sh app         Container App + tick job (tick-job alone: recreate the job)
#   infra/azure-setup.sh postgres    Postgres B1ms (free grant); its URL goes into the app's secret
#   infra/azure-setup.sh rotate-db-password   new admin password, straight into the app's secret
#   infra/azure-setup.sh deploy-id   managed identity that GitHub Actions uses via OIDC
#   infra/azure-setup.sh budget      budget alerts at 20 $ and 50 $
#   infra/set-secrets.sh             (run by a person) GHCR token and Brevo key
#
# Generated passwords and keys go straight into Container App secrets and are never printed.
set -euo pipefail

RG=rg-sanktready
LOC=polandcentral
LOGS=log-sanktready
ENV_NAME=cae-sanktready-plc  # "cae-sanktready" was the deleted Swiss environment
PG=psql-sanktready
DB=sanktready
APP=ca-sanktready
JOB=job-sanktready-tick
DEPLOY_ID=id-sanktready-deploy
REPO=Luggias/AIP-Sankt-Ready
BUDGET_MAIL=${BUDGET_MAIL:-thierry.suhner@student.unisg.ch}

secret() { openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-40; }

base() {
  # The group itself was created in switzerlandnorth first; a group's location is only where
  # its metadata lives, its resources can be anywhere.
  az group create -n $RG -l switzerlandnorth --tags project=sankt-ready course=aip-hsg -o none
  az monitor log-analytics workspace create -g $RG -n $LOGS -l $LOC --retention-time 30 -o none
  # Cost rule: at most 0.1 GB of logs per day.
  az monitor log-analytics workspace update -g $RG -n $LOGS --quota 0.1 -o none
  local ws_id ws_key
  ws_id=$(az monitor log-analytics workspace show -g $RG -n $LOGS --query customerId -o tsv)
  ws_key=$(az monitor log-analytics workspace get-shared-keys -g $RG -n $LOGS --query primarySharedKey -o tsv)
  # WorkloadProfiles mode with only the serverless Consumption profile: same price as before,
  # but unlike the new default "express" environments it supports jobs and has a static IP
  # (needed for the A record of the custom domain).
  az containerapp env create -g $RG -n $ENV_NAME -l $LOC --environment-mode WorkloadProfiles \
    --logs-workspace-id "$ws_id" --logs-workspace-key "$ws_key" -o none
}

postgres() {
  local pg_password database_url
  pg_password=$(secret)
  # Cost rules (plan, package C): one B1ms server, 32 GiB fixed, no autogrow, no HA, no
  # geo-redundant backup. "0.0.0.0" opens the firewall for Azure services only.
  az postgres flexible-server create -g $RG -n $PG -l $LOC \
    --tier Burstable --sku-name Standard_B1ms --version 16 \
    --storage-size 32 --storage-auto-grow Disabled \
    --zonal-resiliency Disabled --geo-redundant-backup Disabled --backup-retention 7 \
    --admin-user sanktadmin --admin-password "$pg_password" \
    --public-access 0.0.0.0 --yes -o none
  az postgres flexible-server db create -g $RG -s $PG -n $DB -o none
  connect_db "$pg_password"
}

connect_db() {
  # Puts the database URL into the app's secret. Without an argument it sets a new admin
  # password first: use "infra/azure-setup.sh rotate-db-password" to rotate it, or if a run
  # broke off after creating the server (the generated password only lived in the script).
  local pg_password=${1:-}
  if [ -z "$pg_password" ]; then
    pg_password=$(secret)
    az postgres flexible-server update -g $RG -n $PG --admin-password "$pg_password" -o none
  fi
  # The password exists only in this URL, inside the Container App secret.
  local database_url="postgresql+psycopg://sanktadmin:${pg_password}@${PG}.postgres.database.azure.com:5432/${DB}?sslmode=require"
  az containerapp secret set -g $RG -n $APP --secrets "database-url=$database_url" -o none
  az containerapp update -g $RG -n $APP --set-env-vars DATABASE_URL=secretref:database-url -o none
}

app() {
  local secret_key tick_secret fqdn
  secret_key=$(secret)
  tick_secret=$(secret)

  # Starts with a placeholder image. DATABASE_URL follows in the postgres step, the GHCR token
  # and the Brevo key in infra/set-secrets.sh, the real image after that.
  az containerapp create -g $RG -n $APP --environment $ENV_NAME \
    --image mcr.microsoft.com/k8se/quickstart:latest --target-port 80 --ingress external \
    --cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 2 \
    --secrets "secret-key=$secret_key" "tick-secret=$tick_secret" \
    --env-vars SECRET_KEY=secretref:secret-key TICK_SECRET=secretref:tick-secret \
      ENVIRONMENT=production TRUSTED_PROXY_HOPS=1 MAIL_BACKEND=console \
    -o none
  fqdn=$(az containerapp show -g $RG -n $APP --query properties.configuration.ingress.fqdn -o tsv)
  az containerapp update -g $RG -n $APP --set-env-vars "APP_BASE_URL=https://$fqdn" -o none

  tick_job
  echo "App: https://$fqdn"
}

tick_job() {
  # FR-9, FR-12, FR-23, FR-30: every 10 minutes the job calls the tick route of the app.
  # Defined as YAML: the CLI flags cannot pass "sh -c" (it reads "-c" as its own option).
  local fqdn tick_secret env_id yaml
  fqdn=$(az containerapp show -g $RG -n $APP --query properties.configuration.ingress.fqdn -o tsv)
  tick_secret=$(az containerapp secret show -g $RG -n $APP --secret-name tick-secret --query value -o tsv)
  env_id=$(az containerapp env show -g $RG -n $ENV_NAME --query id -o tsv)
  yaml=$(mktemp)
  trap 'rm -f "$yaml"' RETURN
  cat > "$yaml" <<YAML
location: $LOC
properties:
  environmentId: $env_id
  configuration:
    triggerType: Schedule
    replicaTimeout: 120
    replicaRetryLimit: 0
    scheduleTriggerConfig:
      cronExpression: "*/10 * * * *"
      parallelism: 1
      replicaCompletionCount: 1
    secrets:
      - name: tick-secret
        value: "$tick_secret"
  template:
    containers:
      - name: tick
        image: curlimages/curl:8.11.1
        resources: {cpu: 0.25, memory: 0.5Gi}
        env:
          - {name: TICK_SECRET, secretRef: tick-secret}
          - {name: TICK_URL, value: "https://$fqdn/internal/tick"}
        command: ["/bin/sh", "-c"]
        args: ['curl -fsS --max-time 90 -X POST -H "X-Tick-Secret: \$TICK_SECRET" "\$TICK_URL"']
YAML
  az containerapp job create -g $RG -n $JOB --yaml "$yaml" -o none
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
  postgres) postgres ;;
  rotate-db-password) connect_db ;;
  app) app ;;
  tick-job) tick_job ;;
  deploy-id) deploy_id ;;
  budget) budget ;;
  *) sed -n '2,20p' "$0"; exit 1 ;;
esac
