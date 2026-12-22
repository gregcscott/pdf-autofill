#!/usr/bin/env bash
# Raise the idle timeout on the load balancer ECS Express Mode created for the service. Express Mode creates it
# with the 60 s default and has no setting for it, and synchronous ingestion (until M6) needs much longer. Its
# infrastructure role can't change load balancer attributes, so the value stays once set. Safe to rerun.
source "$(dirname "$0")/common.sh"

WANT="$(tf_out alb_idle_timeout)"
TG_ARN="$(revision 'loadBalancers[0].targetGroupArn')"
LB_ARN="$(aws elbv2 describe-target-groups --target-group-arns "$TG_ARN" \
  --query 'TargetGroups[0].LoadBalancerArns[0]' --output text)"
HAVE="$(aws elbv2 describe-load-balancer-attributes --load-balancer-arn "$LB_ARN" \
  --query "Attributes[?Key=='idle_timeout.timeout_seconds'].Value" --output text)"

if [ "$HAVE" = "$WANT" ]; then
  echo "Load balancer idle timeout: ${HAVE}s"
else
  aws elbv2 modify-load-balancer-attributes --load-balancer-arn "$LB_ARN" \
    --attributes "Key=idle_timeout.timeout_seconds,Value=$WANT" >/dev/null
  echo "Load balancer idle timeout: ${HAVE}s -> ${WANT}s"
fi
