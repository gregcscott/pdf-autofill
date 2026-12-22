#!/usr/bin/env bash
# Store the Anthropic API key in Secrets Manager, read from the terminal so it stays out of shell history and
# Terraform state, then restart the service so the task picks it up.
source "$(dirname "$0")/common.sh"

read -r -s -p "Anthropic API key (input hidden): " KEY
echo
[ -n "$KEY" ] || { echo "No key entered." >&2; exit 1; }
aws secretsmanager put-secret-value --secret-id "$(tf_out anthropic_secret_id)" \
  --secret-string "$KEY" >/dev/null
unset KEY
aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" --force-new-deployment >/dev/null
echo "Key stored. The service is restarting to pick it up."
