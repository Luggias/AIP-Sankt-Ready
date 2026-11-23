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
#   infra/azure-setup.sh app-db-user      app's own database user (again: new password for it)
#   infra/azure-setup.sh rotate-db-password   new admin password, into secret db-admin-url
#   infra/azure-setup.sh deploy-id   managed identity that GitHub Actions uses via OIDC
#   infra/azure-setup.sh budget      budget alerts at 20 $ and 50 $
#   infra/set-secrets.sh             (run by a person) GHCR token and Brevo key
#
# Generated passwords and keys go straight into Container App secrets and are never printed,
# nor passed on the command line (see as_file).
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

# Secret values never go on the command line, where `ps` on this machine could read them
# (review of package C). The Azure CLI reads any argument from a file given as "@path".
SECRET_FILES=()
as_file() {
  local f
  f=$(mktemp)  # mode 600
  printf '%s' "$1" > "$f"
  SECRET_FILES+=("$f")
  printf '@%s' "$f"
}
cleanup() { [ ${#SECRET_FILES[@]} -eq 0 ] || rm -f "${SECRET_FILES[@]}"; }
trap cleanup EXIT

app_exists() { az containerapp show -g $RG -n $APP -o none 2>/dev/null; }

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
  local pg_password
  pg_password=$(secret)
  # Cost rules (plan, package C): one B1ms server, 32 GiB fixed, no autogrow, no HA, no
  # geo-redundant backup. "0.0.0.0" opens the firewall for Azure services; the app connects
  # with its own user that has rights only on its database (app_db_user).
  az postgres flexible-server create -g $RG -n $PG -l $LOC \
    --tier Burstable --sku-name Standard_B1ms --version 16 \
    --storage-size 32 --storage-auto-grow Disabled \
    --zonal-resiliency Disabled --geo-redundant-backup Disabled --backup-retention 7 \
    --admin-user sanktadmin --admin-password "$(as_file "$pg_password")" \
    --public-access 0.0.0.0 --yes -o none
  az postgres flexible-server db create -g $RG -s $PG -n $DB -o none
  store_admin_url "$pg_password"
  app_db_user
}

pg_url() { echo "postgresql+psycopg://$1:$2@${PG}.postgres.database.azure.com:5432/${DB}?sslmode=require"; }

store_admin_url() {
  # The admin URL lives in the secret "db-admin-url", which no environment variable uses:
  # the app never sees it; it is only for app_db_user and for people with rights on the group.
  az containerapp secret set -g $RG -n $APP \
    --secrets "$(as_file "db-admin-url=$(pg_url sanktadmin "$1")")" -o none
}

rotate_admin_password() {
  # New admin password, straight into "db-admin-url". Also the way out when a run broke off
  # after creating the server (the generated password only lived in the script).
  local pg_password
  pg_password=$(secret)
  az postgres flexible-server update -g $RG -n $PG --admin-password "$(as_file "$pg_password")" -o none
  store_admin_url "$pg_password"
}

app_db_user() {
  # Least privilege (review of package C): the app connects as "sanktready_app", which owns
  # the tables of its database (so migrations work) but cannot create roles, cannot read other
  # databases and is not an Azure admin. Running it again sets a new password for that user.
  local my_ip admin_url app_password status=0
  my_ip=$(curl -fsS https://api.ipify.org)
  admin_url=$(az containerapp secret show -g $RG -n $APP --secret-name db-admin-url --query value -o tsv)
  app_password=$(secret)
  # Only for this run: let this machine reach the server.
  az postgres flexible-server firewall-rule create -g $RG -s $PG -n setup-temporary \
    --start-ip-address "$my_ip" --end-ip-address "$my_ip" -o none
  ADMIN_URL="$admin_url" APP_PASSWORD="$app_password" uv run --quiet python - <<'PY' || status=$?
import os

import psycopg

url = os.environ["ADMIN_URL"].replace("postgresql+psycopg://", "postgresql://")
password = os.environ["APP_PASSWORD"]
with psycopg.connect(url, autocommit=True) as db:
    exists = db.execute("SELECT 1 FROM pg_roles WHERE rolname = 'sanktready_app'").fetchone()
    verb = "ALTER" if exists else "CREATE"
    db.execute(f"{verb} ROLE sanktready_app LOGIN PASSWORD '{password}'")
    db.execute("GRANT sanktready_app TO sanktadmin")  # needed to hand over ownership
    db.execute("REVOKE ALL ON DATABASE sanktready FROM PUBLIC")
    db.execute("GRANT CONNECT, TEMPORARY ON DATABASE sanktready TO sanktready_app")
    db.execute("ALTER SCHEMA public OWNER TO sanktready_app")
    # Tables and views; the id sequences belong to their table and move along with it.
    for kind, name in db.execute(
        "SELECT CASE c.relkind WHEN 'v' THEN 'VIEW' ELSE 'TABLE' END, c.relname"
        " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v')"
    ).fetchall():
        db.execute(f'ALTER {kind} public."{name}" OWNER TO sanktready_app')
print("sanktready_app ready")
PY
  az postgres flexible-server firewall-rule delete -g $RG -s $PG -n setup-temporary --yes -o none
  [ "$status" -eq 0 ] || return "$status"
  az containerapp secret set -g $RG -n $APP \
    --secrets "$(as_file "database-url=$(pg_url sanktready_app "$app_password")")" -o none
  az containerapp update -g $RG -n $APP --set-env-vars DATABASE_URL=secretref:database-url -o none
}

app() {
  local secret_key tick_secret fqdn
  # Running it again must not create new secrets: the tick job would keep the old tick secret
  # and get 403 (review of package C). Change an existing app with "az containerapp update".
  if app_exists; then
    echo "$APP exists already; nothing changed."
    return 0
  fi
  secret_key=$(secret)
  tick_secret=$(secret)

  # At most one replica (review of PR #4 by CS 2): the rate limits and the daily mail budget
  # count in memory, so a second replica would double them (560 mails/day > Brevo's 300).
  # Starts with a placeholder image. DATABASE_URL follows in the postgres step, the GHCR token
  # and the Brevo key in infra/set-secrets.sh, the real image after that.
  az containerapp create -g $RG -n $APP --environment $ENV_NAME \
    --image mcr.microsoft.com/k8se/quickstart:latest --target-port 80 --ingress external \
    --cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 1 \
    --secrets "$(as_file "secret-key=$secret_key")" "$(as_file "tick-secret=$tick_secret")" \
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
  yaml=$(mktemp)  # holds the tick secret; removed below and, on failure, by the EXIT trap
  SECRET_FILES+=("$yaml")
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
  rm -f "$yaml"
}

deploy_id() {
  # GitHub Actions logs in as this identity (OIDC): no password, no Entra app registration.
  local sub client_id principal_id
  sub=$(az account show --query id -o tsv)
  az identity create -g $RG -n $DEPLOY_ID -l $LOC -o none
  client_id=$(az identity show -g $RG -n $DEPLOY_ID --query clientId -o tsv)
  principal_id=$(az identity show -g $RG -n $DEPLOY_ID --query principalId -o tsv)
  # The subject must be exactly what GitHub sends. Repos with "immutable subject claims" (the
  # default for this repo) send owner and repo with their IDs, e.g.
  # repo:Luggias@157932318/AIP-Sankt-Ready@1461179331:ref:refs/heads/main, so ask GitHub for the
  # prefix instead of building it from the name (first deploy failed with AADSTS700213).
  local prefix
  prefix=$(gh api "repos/${REPO}/actions/oidc/customization/sub" --jq .sub_claim_prefix 2>/dev/null)
  prefix=${prefix:-repo:${REPO}}
  az identity federated-credential create -g $RG --identity-name $DEPLOY_ID -n github-main-immutable \
    --issuer https://token.actions.githubusercontent.com \
    --subject "${prefix}:ref:refs/heads/main" \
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
  rotate-db-password) rotate_admin_password ;;
  app-db-user) app_db_user ;;
  app) app ;;
  tick-job) tick_job ;;
  deploy-id) deploy_id ;;
  budget) budget ;;
  *) sed -n '2,22p' "$0"; exit 1 ;;
esac
