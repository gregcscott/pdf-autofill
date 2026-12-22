# PA Autofill

Fills blank payer prior authorization PDF forms with a clinic's patient data. See [PLAN.md](PLAN.md) for the
design, decisions and milestones.

**Synthetic data only.** There is no login, BAA or audit logging yet, so real patient data must not be used
(see PLAN.md §6).

## Run it locally

Needs Docker Desktop.

```sh
make up-fake # build and start Postgres, S3 storage, the API and the web app, with the free fake labeler
make seed    # load the canonical schema, 2 test clinics and 25 synthetic patients each
make forms   # download the sample payer forms (not stored in git)
```

`make up` starts the same stack with real LLM labeling: every form uploaded then sends its pages to the
Anthropic API (paid), using `ANTHROPIC_API_KEY` from `.env` in the repo root. With `make up-fake`, labels come
from the PDF's own tooltips and nothing is linked to the canonical schema.

- Web app: http://localhost:5173
- API docs: http://localhost:8000/docs
- Postgres: `localhost:5433`, user/password/database `autofill`
- S3 storage (SeaweedFS): `localhost:8333`, access key and secret `local`

`make help` lists everything else: `test`, `logs`, `psql`, `migrate`, `reset-db`, `down`.

## Templates and accuracy

Upload a blank fillable form under **Templates**. The API reads its fields, asks the LLM to label each one and
link it to the canonical schema, and opens the review screen: click a box on the page or a row in the list,
fix the label or link, decide on proposed new canonical fields, then **Mark ready**.

Accuracy is measured against answer keys for the sample forms (`samples/answer-keys/`). To make one, upload a
sample form, check every link by hand, mark it ready and click **Save as answer key**. Then:

```sh
make eval          # PAID: labels every sample form that has an answer key, scores it, records responses
make eval-replay   # free: scores the recorded responses again
```

`make eval` lists the forms and pages it will send and asks before sending anything. It writes a report to
`samples/eval-results/` and saves the responses to `backend/tests/fixtures/labeling/`, which `make test`
replays. `make test` never calls the API.

## Filling a form

Under **Fill a form**, pick a patient (from the clinic chosen in the top bar) and a template marked ready. Each
field starts with the patient's value, read through the canonical links exactly as stored. Type in the request
details, tick the boxes (the record's value is shown next to them as a hint), check the rest against the page
preview, then **Download PDF**. The PDF is filled and flattened; text that doesn't fit, even shrunk, is printed in
full on a continuation sheet at the end. Signatures stay blank. Nothing about a fill is saved.

## Deploying to AWS

Terraform in `infra/` runs the app as an ECS Express Mode service on Fargate, which provides HTTPS on an
AWS-provided URL, with RDS Postgres and S3. One container serves both the API and the built UI (root
`Dockerfile`). Testers log in with a shared password (`make aws-password`). See [infra/README.md](infra/README.md); in short: `make aws-init aws-bootstrap aws-apply
aws-set-anthropic-key aws-seed`, then `make aws-deploy` after each change.

## Layout

```
backend/          FastAPI app (Python 3.12, uv)
  app/            API, models, mapping lookups, storage, eval command
  app/ingest/     field extraction, page rendering, LLM labeling, ingestion
  app/fill/       value lookup for the preview, PDF fill and flatten (text fitting, continuation sheet)
  app/pdf/        PDF kind detection
  app/seed/       canonical schema v1, test clinic shapes, synthetic patient generator
  alembic/        database migrations
  scripts/        fetch_sample_forms.py (used by `make forms`)
  tests/          pytest; DB tests use a separate autofill_test database; fixtures/labeling holds
                  recorded LLM responses
infra/            Terraform for AWS, and the deploy, one-off task and key scripts
frontend/         React + Vite + TypeScript
  src/api/        API client, types, and stubs for building screens before their API exists
samples/forms/    sources.json (committed), manifest.json (generated), pdfs/ (git-ignored)
samples/answer-keys/   hand-checked field → canonical links per sample form
samples/eval-results/  eval reports
```

## Working UI-first

Each feature starts with its screen. Add the new API calls to `frontend/src/api/client.ts` with a stub in
`stubs.ts`, then build the screen against the stubs:

```sh
cd frontend && npm install && npm run dev:stubs   # http://localhost:5173 with stub data, no backend needed
```

Then build the real endpoint and switch back to `make up-fake`.

## Test data

- **Riverside Family Medicine**: flat records with abbreviated names (`pt_first_nm`, `ins_member_no`).
- **Lakeshore Specialty Partners**: nested records (`name.given`, `coverages[0].memberId`).

Values are form-ready in both (dates as `MM/DD/YYYY`). Each clinic links its fields to the shared canonical
schema. Seeding is deterministic, and it includes edge cases on purpose: long, accented and hyphenated names,
missing middle names and emails, Medicaid plans without group numbers, and secondary insurance.
