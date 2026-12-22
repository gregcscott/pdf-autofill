#!/usr/bin/env bash
# Build the production image, push it to ECR as :latest and :<git commit>, and roll the service onto it.
#   deploy.sh              build, push, redeploy
#   deploy.sh --push-only  build and push (first deploy, before the service exists)
set -euo pipefail
INFRA_DIR="$(cd "$(dirname "$0")/.." && pwd)"
REPO_ROOT="$(cd "$INFRA_DIR/.." && pwd)"
REPO="$(terraform -chdir="$INFRA_DIR" output -raw ecr_repository_url)"
# From the registry URL (<account>.dkr.ecr.<region>.amazonaws.com/...), which exists before anything else does.
REGISTRY="${REPO%%/*}"
export AWS_REGION="$(echo "$REGISTRY" | cut -d. -f4)"

COMMIT="$(git -C "$REPO_ROOT" rev-parse --short HEAD)"
if [ -n "$(git -C "$REPO_ROOT" status --porcelain)" ]; then
  COMMIT="$COMMIT-dirty"
fi

aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY"
docker build --platform linux/arm64 -t "$REPO:$COMMIT" -t "$REPO:latest" "$REPO_ROOT"
docker push "$REPO:$COMMIT"
docker push "$REPO:latest"
[ "${1:-}" = "--push-only" ] && exit 0

source "$INFRA_DIR/scripts/common.sh"
aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" --force-new-deployment >/dev/null
echo "Deploying $COMMIT. Waiting for the service to settle (a few minutes)..."
aws ecs wait services-stable --cluster "$CLUSTER" --services "$SERVICE"
"$INFRA_DIR/scripts/set-idle-timeout.sh"
echo "Live: $(tf_out url)"
