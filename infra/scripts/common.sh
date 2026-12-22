# Shared by the scripts in this folder: reads Terraform outputs. Run from the repo root via make.
set -euo pipefail
INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tf_out() { terraform -chdir="$INFRA_DIR" output -raw "$1"; }
REGION="$(tf_out region)"
export AWS_REGION="$REGION"
CLUSTER="$(tf_out cluster)"
SERVICE="$(tf_out service)"

# ECS Express Mode keeps the task definition, network settings and load balancer on the service's active
# revision, not on the service itself.
revision() {
  local arn
  arn="$(aws ecs describe-express-gateway-service --service-arn "$(tf_out service_arn)" \
    --query 'service.activeConfigurations[0].serviceRevisionArn' --output text)"
  aws ecs describe-service-revisions --service-revision-arns "$arn" --query "serviceRevisions[0].$1" --output text
}
