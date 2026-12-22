# AWS deployment (M3)

Terraform for PLAN.md §7. It runs one Fargate task (the API plus the built UI, from the root `Dockerfile`) as an
**ECS Express Mode** service. ECS creates the load balancer, the HTTPS certificate and an AWS-provided URL, so no
domain is needed. Also: RDS Postgres, an S3 bucket for template PDFs, Secrets Manager for the database password,
the shared app password and the Anthropic key, and CloudWatch logs.

**Synthetic data only.** There is no real login yet, only one shared password (HTTP basic auth, any username;
`make aws-password` shows it). Everyone who has it can upload templates, trigger paid labeling and fill forms, so
share it narrowly and set a monthly spend limit on the Anthropic account (PLAN.md §6). The URL itself is public:
its TLS certificate is published in Certificate Transparency logs, and scanners start probing within minutes. Only
`/api/health`, for the load balancer's health check, answers without the password.

## What it creates

| Piece | Details |
|---|---|
| Network | VPC with 2 public subnets (load balancer, task) and 2 private subnets (RDS). No NAT gateway |
| Service | ECS Express Mode on Fargate, ARM64, 1 vCPU / 2 GB, exactly one task. Migrations run at container start |
| Load balancer | Created and managed by Express Mode: HTTPS on an AWS-provided hostname. `set-idle-timeout.sh` raises its idle timeout from 60 s to 1200 s for synchronous ingestion |
| RDS | Postgres 17, db.t4g.micro, 20 GB gp3, encrypted, private, 7-day backups |
| S3 | Private, encrypted, TLS-only bucket for blank template PDFs |
| Secrets | `pa-autofill/db-password` (generated), `pa-autofill/anthropic-api-key` (set by you) |
| ECR | Image repository, keeps the last 10 images |
| Budget | Optional AWS monthly budget email alerts |

Rough cost while running: about $70 a month (Fargate ~$29, load balancer ~$18, RDS ~$14, public IPv4 addresses
~$11, secrets and logs ~$2), plus Anthropic usage.

## Needs

- Terraform 1.10+, the AWS CLI v2 and Docker
- AWS credentials for the target account with admin rights

## First deploy

```sh
cp infra/terraform.tfvars.example infra/terraform.tfvars   # region, llm_mode, budget
make aws-init
make aws-bootstrap          # image registry, then build and push the first image
make aws-apply              # everything else (~15 min, mostly RDS), then the idle timeout
make aws-set-anthropic-key  # prompts for the key; skip if llm_mode = "fake"
make aws-seed               # canonical schema + synthetic test clinics
```

Then open the `url` output (`terraform -chdir=infra output url`) and log in with any username and the password
from `make aws-password`. To change the password: `terraform -chdir=infra apply -replace=random_password.app`, then
`make aws-deploy`. Give it a minute after the first apply: requests
can hang briefly while the load balancer rule settles.

## Later

- `make aws-deploy` after each change: tags the image with the git commit and `latest`, forces a new deployment,
  waits for it, and checks the idle timeout. It takes about 10 minutes: a canary rollout, then the old task
  drains for 5 minutes
- `make aws-logs` follows the logs, including each LLM page request
- `make aws-plan` / `make aws-apply` for infrastructure changes
- `make aws-destroy` removes everything. It takes a final RDS snapshot (`pa-autofill-final`) unless
  `db_skip_final_snapshot = true`; delete an old snapshot of that name before destroying again

## Notes

- State is local (`infra/terraform.tfstate`, git-ignored) and contains the database password. Move it to an S3
  backend before anyone else deploys.
- The Anthropic key never passes through Terraform. Until it's set, uploads fail with an authentication error.
- Answer keys and `make eval` are local only: the image has no `samples/`.
- Express Mode keeps the task definition, network settings and target group on the service's active revision,
  not on the service; the scripts read them from there (`revision` in `scripts/common.sh`).
- The tasks carry only our security group (`pa-autofill-task`), not one of Express Mode's, so its rule allowing
  the app port from inside the VPC is what lets the load balancer reach them.
- Express Mode allows no load balancer timeout setting, so the idle timeout is set on its load balancer directly.
  ECS's infrastructure role can't change load balancer attributes, so the value should stay; `make aws-deploy`
  checks it every time anyway.
- Uploads are synchronous until M6. Express Mode deploys are canary deployments; the old task drains for up to
  5 minutes, so an upload during a deploy usually finishes.
