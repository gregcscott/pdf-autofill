# PA Autofill

Fills blank payer prior authorization PDF forms with a clinic's patient data. See [PLAN.md](PLAN.md) for the
design, decisions and milestones.

**Synthetic data only.** There is no login, BAA or audit logging yet, so real patient data must not be used
(see PLAN.md §6).

## Run it locally

Needs Docker Desktop.

```sh
make up      # build and start Postgres, the API and the web app
make seed    # load the canonical schema, 2 test clinics and 25 synthetic patients each
make forms   # download the sample payer forms (not stored in git)
```

- Web app: http://localhost:5173
- API docs: http://localhost:8000/docs
- Postgres: `localhost:5433`, user/password/database `autofill`

`make help` lists everything else: `test`, `logs`, `psql`, `migrate`, `reset-db`, `down`.

## Layout

```
backend/          FastAPI app (Python 3.12, uv)
  app/            API, models, mapping lookups, PDF inspection
  app/seed/       canonical schema v0, test clinic shapes, synthetic patient generator
  alembic/        database migrations
  scripts/        fetch_sample_forms.py (used by `make forms`)
  tests/          pytest; DB tests use a separate autofill_test database
frontend/         React + Vite + TypeScript
  src/api/        API client, types, and stubs for building screens before their API exists
samples/forms/    sources.json (committed), manifest.json (generated), pdfs/ (git-ignored)
```

## Working UI-first

Each feature starts with its screen. Add the new API calls to `frontend/src/api/client.ts` with a stub in
`stubs.ts`, then build the screen against the stubs:

```sh
cd frontend && npm install && npm run dev:stubs   # http://localhost:5173 with stub data, no backend needed
```

Then build the real endpoint and switch back to `make up`.

## Test data

- **Riverside Family Medicine**: flat records with abbreviated names (`pt_first_nm`, `ins_member_no`).
- **Lakeshore Specialty Partners**: nested records (`name.given`, `coverages[0].memberId`).

Values are form-ready in both (dates as `MM/DD/YYYY`). Each clinic links its fields to the shared canonical
schema. Seeding is deterministic, and it includes edge cases on purpose: long, accented and hyphenated names,
missing middle names and emails, Medicaid plans without group numbers, and secondary insurance.
