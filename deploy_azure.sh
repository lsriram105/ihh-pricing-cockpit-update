#!/usr/bin/env bash
set -euo pipefail
# Set these before running
: "${RESOURCE_GROUP:?}" "${LOCATION:?}" "${ACR_NAME:?}" "${APP_NAME:?}"
IMAGE="${ACR_NAME}.azurecr.io/ihh-pricing-cockpit:latest"
az acr build --registry "$ACR_NAME" --image ihh-pricing-cockpit:latest .
az webapp config container set --resource-group "$RESOURCE_GROUP" --name "$APP_NAME" --container-image-name "$IMAGE"
az webapp config appsettings set --resource-group "$RESOURCE_GROUP" --name "$APP_NAME" --settings WEBSITES_PORT=8050 DEMO_MODE=false
