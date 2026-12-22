#!/usr/bin/env bash
# Run a one-off command in a fresh copy of the API task (same image, env, secrets and network), wait, and show
# its logs.
#   infra/scripts/run-task.sh python -m app.seed
source "$(dirname "$0")/common.sh"

[ $# -gt 0 ] || { echo "usage: $0 <command> [args...]" >&2; exit 2; }

read -r TASK_DEF SUBNETS SEC_GROUPS <<<"$(revision '[taskDefinition, join(`,`, networkConfiguration.awsvpcConfiguration.subnets), join(`,`, networkConfiguration.awsvpcConfiguration.securityGroups)]')"
CONTAINER="$(aws ecs describe-task-definition --task-definition "$TASK_DEF" \
  --query 'taskDefinition.containerDefinitions[0].name' --output text)"
OVERRIDES="$(python3 -c 'import json, sys; print(json.dumps({"containerOverrides": [{"name": sys.argv[1], "command": sys.argv[2:]}]}))' "$CONTAINER" "$@")"

TASK_ARN="$(aws ecs run-task \
  --cluster "$CLUSTER" \
  --task-definition "$TASK_DEF" \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[$SUBNETS],securityGroups=[$SEC_GROUPS],assignPublicIp=ENABLED}" \
  --overrides "$OVERRIDES" \
  --query 'tasks[0].taskArn' --output text)"
echo "Started $TASK_ARN. Waiting for it to finish..."
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK_ARN"

TASK_ID="${TASK_ARN##*/}"
aws logs get-log-events --log-group-name "$(tf_out log_group)" --log-stream-name "api/$CONTAINER/$TASK_ID" \
  --query 'events[].message' --output text | tr '\t' '\n'
EXIT_CODE="$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK_ARN" \
  --query 'tasks[0].containers[0].exitCode' --output text)"
echo "Exit code: $EXIT_CODE"
[ "$EXIT_CODE" = "0" ]
