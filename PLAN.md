# PDF Autofill for Prior Authorization: Plan (v0.4)

---

## 1. What we're building

A user uploads blank payer PDF forms to build a shared template library. Later they pick a patient and a
template, and the system fills the form from that patient's data and produces a PDF to download.

| Phase | When | Input | Output | Sees patient data? |
|---|---|---|---|---|
| 1. Ingestion | Template upload | Blank PDF | Labeled form fields, each linked to a canonical field | No |
| 2. Fill | User request | Template + patient + details typed in by the user | Filled, flattened PDF | Yes, but no LLM is involved |

The LLM is only used on blank forms and field names, never on patient values.

### In v1 (M0 to M2)
- Fillable (AcroForm) PDFs only
- Two test clinics with different field names and structure
- LLM labeling at upload, followed by human review
- Values inserted **exactly as stored**, with a preview the user can edit
- Text fields, and dropdowns where the value exactly matches an option. **The user ticks checkboxes and radio buttons in the preview**
- UI first, synchronous API calls, no CLIs, no login

### Later milestones
AWS, mapping expressions, validation, async processing, flat/scanned PDFs, real-data readiness (§8).

### Not scheduled
XFA forms, attachments, e-signature, fax or electronic submission, LLM-drafted clinical text, a clinic-schema API.

---

## 2. Phase 1: Ingestion

### 2.1 Detect the PDF kind

| Kind | How to detect | v1 behavior |
|---|---|---|
| **AcroForm** (fillable) | `/AcroForm` with fields | Supported |
| **XFA** (Adobe LiveCycle) | `/XFA` key in the AcroForm | Rejected with a clear message |
| **Flat, digital text** | No fields, has a text layer | Rejected until M7 |
| **Scanned** | Mostly images, no text layer | Rejected until M7 |

### 2.2 Extract the fields
**A. Structure, read in code.** For every field: name, type, page, rectangle, checkbox/radio export values, dropdown
options, MaxLen, comb/multiline/Required/ReadOnly flags, JavaScript format actions, and tooltip. Everything is
stored even where v1 doesn't use it, so later milestones don't need templates uploaded again.

**B. Meaning, from the LLM.** For each page we send:
1. the page image with every field outlined and numbered (we draw the boxes, so positions come from the PDF)
2. the field list from A, with the text found near each field

and get back structured JSON per field: `label`, `description`, `section`, `canonical_field`, `confidence`, and,
when nothing in the canonical schema fits, a `proposed_canonical_field`.

**C. Human review.** The review screen shows the page with field overlays and the LLM's labels. The reviewer
corrects labels, changes canonical links, and approves or rejects proposed canonical fields. Status goes
`processing → needs_review → ready`, or `failed` if ingestion errors out (the PDF and the fields read in step A
are kept, so it can be retried). A template can only be marked ready once every proposal has a decision.

### 2.3 Template library
- One **global** library shared by all clinics.
- SHA-256 catches exact duplicates. Payers revise forms, so templates have versions.

---

## 3. Mapping: one canonical schema

```
form field ──(ingestion, reviewed)──▶ canonical field ◀──(clinic setup, seeded)── clinic field
```

- We own one canonical schema of roughly 100–150 fields, with names borrowed from FHIR R4 (`patient.name.given`, `coverage.member_id`, `prescriber.npi`, …).
- Each form field links to at most one canonical field. Each clinic field links to at most one canonical field. Filling is a lookup through that link, with no per-form, per-clinic mapping.
- **When a form field doesn't fit:** the LLM proposes a new canonical field and the reviewer approves it. It stays blank at fill time until a clinic field is linked to it, and the user can type the value in the preview.

| Link | Created | Stored in |
|---|---|---|
| Form field → canonical field | Ingestion + review | `template_fields.canonical_key` |
| Clinic field → canonical field | Clinic setup (seeded for now) | `clinic_field_links` |

### 3.1 Values go in as is
v1 does no transforms: no date reformatting, name joining or splitting, or code translation. The canonical schema
therefore carries common variants as separate fields (for example full name as well as given and family name).
A clinic that stores only one variant leaves the other blank.

### 3.2 Mapping expressions (M4)
M4 replaces plain links with small, safe expressions for:
- splitting and joining (names, addresses, diagnosis lists)
- formatting (dates, phones)
- code to checkbox (`F` → tick "Female"; true/false → Yes/No)
- choosing among many (primary or secondary insurance)
- constants and computed values (clinic address, age)

Leading option: JMESPath plus a fixed set of operations. Decide at the start of M4.

---

## 4. Clinic data

- Each clinic has a versioned **JSON Schema** describing its own patient data, seeded directly into the database.
- Patients are **JSONB documents** in their clinic's shape.

**Test clinics** differ in field names and structure, but store values in form-ready formats (dates as `MM/DD/YYYY`).
Messier values, such as `19800412`, arrive with M4.
- **Clinic A, flat:** abbreviated snake_case, such as `pt_first_nm` and `ins_member_no`
- **Clinic B, nested:** `name.given`, `coverage.memberId`, and so on

**Seed script:** Faker plus small curated code lists, about 25 patients per clinic. It includes edge cases on
purpose: missing fields, long names, accented characters. Same seed, same patients every time.

---

## 5. Phase 2: Filling

1. Load the template's fields and the clinic's links, and look up each value in the patient record.
2. **Preview:** every form field with its value, blanks highlighted. The user edits values, types in request details (drug, procedure, diagnosis, urgency) where the patient record has none, and ticks boxes.
3. Fill the PDF, generate the field appearances, **flatten**, and return it.

**Nothing about a fill is saved:** no PDF, values or edits. Each fill starts fresh.

**Until M5, the preview is the only check on values.**

**Details to get right**
- **Long text:** shrink to a minimum size, then continue on an extra page.
- **Checkbox values** must exactly match the PDF's own state names.
- **Fonts:** embed one that covers accented characters.
- **Signatures:** always left blank.

**How it's built (M2):** each widget's own appearance is drawn into the page (ticked boxes use the form's own
check marks), values are drawn on top in Liberation Sans (SIL OFL, Arial metrics, covers accented and Vietnamese
names), then every widget and the AcroForm are removed. Text shrinks to 6pt, then is cut off with "(full text on
page N)" and printed in full on a continuation sheet headed with the patient's name, date of birth and member ID
from the form's own values. Comb fields drop characters past their last box, and the preview warns. Fill only
works on templates marked ready.

**Libraries:** `pypdf` (BSD) for reading, filling and flattening, `reportlab` (BSD) for drawing text with an embedded
font, `pypdfium2` (BSD/Apache) for page images. Not PyMuPDF: it's AGPL, which would require a paid license or
publishing our source for a hosted service.

---

## 6. Risks and rules

- **Synthetic data only until M8.** Without login, a BAA and audit logs, real patient data must not go into any environment.
- **One shared password on AWS (M3), no real login.** The URL is public (it shows up in Certificate Transparency logs), so the whole app sits behind a single shared password (HTTP basic auth). Everyone who has the password can edit templates and trigger paid LLM calls, so share it narrowly and set a monthly spend limit on the Anthropic account.
- **Accuracy is measured.** Each sample form gets a hand-checked answer key (form field → canonical field), stored in `samples/answer-keys/`. A key is made in the app: upload the sample form, correct every link in review, mark it ready, then "Save as answer key". Measuring a form against its key needs real LLM calls, so it's a separate command (`make eval`) run by hand when prompts or models change, not part of `make test`. It reports accuracy, link recall and link precision per form, and writes a report to `samples/eval-results/`.
- **Automated tests never call the Anthropic API.** All LLM calls go through one small client interface. Tests use a fake client that returns saved responses (for example, replaying one real labeling run per sample form), so `make test` is free and gives the same result every run. Only an explicit command such as `make eval` makes paid calls, and it prints how many forms and pages it will send and asks first. A live `make eval` also saves the responses to `backend/tests/fixtures/labeling/` for the tests to replay; `make eval-replay` scores them again for free. `make up-fake` runs the app with a labeler that reads tooltips and makes no calls. **The user runs these commands by hand. Claude never runs them**, including the one-time runs that record responses for the tests: Claude prepares the command and asks the user to run it.
- **Electronic prior auth is growing.** FHIR-based names keep that route open.

---

## 7. Architecture

```
        React UI (upload, review, fill, download)
                        │ synchronous HTTP
                     FastAPI
            ingestion service · fill service
              │            │             │
          Postgres     S3 / MinIO    Anthropic API
                      (blank PDFs)  (ingestion only)
```

- **Backend:** Python 3.12, FastAPI, SQLAlchemy, Alembic, Pydantic
- **Frontend:** React, Vite, TypeScript. Page images for review are rendered by the API (pypdfium2), with field overlays drawn in the browser
- **LLM:** Anthropic Python SDK, `claude-opus-5-5` at effort `high`, structured outputs (the canonical key is an enum of real keys), server-side refusal fallback. Bedrock comes in M8
- **Local:** docker compose with Postgres, SeaweedFS (S3-compatible storage for uploaded PDFs), api and web
- **AWS (M3), in Terraform:** ECS Express Mode on Fargate (it creates the ALB, TLS certificate and an AWS-provided
  HTTPS URL, so no domain is needed), RDS Postgres, S3, Secrets Manager (Anthropic key, shared app password), CloudWatch. One container
  serves the API and the built UI. One ARM64 task in public subnets with no NAT gateway; RDS in private subnets.
  Express Mode has no ALB timeout setting, so a script raises the idle timeout on its ALB to 1200 s for
  synchronous ingestion. The Anthropic key is set outside Terraform so it never lands in state. Deploys push
  `:latest` plus the git commit to ECR and force a new ECS deployment
- **Expected scale:** under 10 clinics, 200 templates and 1,000 fills a day

### API

| Endpoint | Does | Milestone |
|---|---|---|
| `GET /clinics` | List clinics for the clinic picker | M0 |
| `GET /patients?clinic_id=` | List a clinic's patients | M0 |
| `POST /templates` | Upload a PDF, run ingestion, return the labeled fields | M1 |
| `POST /templates/{id}/ingest` | Retry ingestion after a failure | M1 |
| `GET /templates`, `GET /templates/{id}` | List templates, load one for review | M1 |
| `PATCH /templates/{id}/fields/{field_id}` | Correct a label or canonical link | M1 |
| `POST /templates/{id}/approve` | Mark a template `ready` | M1 |
| `DELETE /templates/{id}` | Remove a template and its PDF | M1 |
| `GET /templates/{id}/pages/{n}.png`, `GET /templates/{id}/pdf` | Page images for review, the original PDF | M1 |
| `POST /templates/{id}/answer-key` | Save a ready sample-form template as its answer key (local only) | M1 |
| `GET /canonical-fields`, `POST /canonical-fields` | List fields, approve a proposed one | M1 |
| `POST /fills/preview` | Look up values for a template + patient. Saves nothing | M2 |
| `POST /fills/pdf` | Take the final values, return the PDF. Saves nothing | M2 |

**Synchronous ingestion:** run page calls concurrently, set timeouts explicitly, show progress in the UI, and save the
PDF before calling the LLM. Keep ingestion and fill as plain functions with no HTTP code, so M6 can move them to a worker.

### Data model
```
clinics(id, slug, name)
clinic_schemas(id, clinic_id, version, json_schema)
patients(id, clinic_id, clinic_schema_id, data)
canonical_fields(key, label, description, value_type, category, position, source)   -- source: seed | review
clinic_field_links(id, clinic_schema_id, canonical_key, source_path)

templates(id, payer, name, version, filename, sha256, pdf_kind, status, storage_key,              -- M1
          page_count, pages, error, ingest_meta)
template_fields(id, template_id, position, pdf_field_name, field_type, page, rect, widgets,      -- M1
                options, export_values, max_len, flags, format_action, tooltip, nearby_text,
                label, description, section, canonical_key, proposed_canonical_field,
                option_labels, confidence, reviewed)
```

---

## 8. Milestones

Each feature is built **UI first** against stubbed responses, then the real API behind it.

| # | Milestone | UI | Backend | Done when |
|---|---|---|---|---|
| M0 ✅ | Foundations | App shell, navigation, clinic picker, patient list | Repo, docker compose, migrations, sample forms, seed script | The app runs locally showing 2 clinics × 25 patients, and sample forms are sorted by kind |
| M1 🔨 | Template ingestion | Upload, template list, review screen with overlays | Kind detection, field extraction, LLM labeling, canonical field proposals, answer keys | A user uploads a sample form, corrects it, and marks it ready. We have accuracy numbers |
| M2 🔨 | Autofill | Patient and form picker, editable preview, download | Value lookup, PDF fill and flatten | A user at either clinic fills and downloads a correct PDF |
| M3 🔨 | AWS deployment | None | Terraform for §7, longer load balancer timeout for ingestion | Testers can use it at a URL, with synthetic data |
| M4 | Mapping expressions | Edit and preview mappings | Expressions (§3.2), messier test data | Dates, names and checkboxes fill correctly from unformatted data |
| M5 | Validation | Warnings in the preview, rule editing in review | Rules from the PDF, the LLM and canonical fields | Bad or missing values are flagged. Missing required fields warn and need confirmation |
| M6 | Async processing | Progress, leave and come back | SQS queue and worker | Long ingestions survive a closed tab |
| M7 | Flat and scanned PDFs | Draw and adjust boxes in review | Convert to fillable at ingestion: detect lines and boxes, OCR, then label as usual | Flat sample forms work end to end |
| M8 | Real-data readiness | Login | Auth, clinic isolation, Bedrock or an Anthropic BAA, audit logs, encryption and retention review | Safe to use with real patient data, after a compliance review |

---

## 9. Sample forms

A mix of pharmacy and medical forms, covering fillable, flat and XFA where we can find them. They're saved in
`samples/forms/` with a `manifest.json` (source URL, date retrieved, kind). They're public payer documents used only for
internal testing, so the PDFs are git-ignored and not redistributed.

---

## 10. Decisions log

| Date | Decision |
|---|---|
| 2026-12-21 | Validation becomes its own later milestone. When it arrives, missing required fields warn and need confirmation |
| 2026-12-21 | No CLIs. Each feature starts with its UI |
| 2026-12-21 | Ingestion and autofill are synchronous for now. Async is a later milestone |
| 2026-12-21 | AWS deployment comes right after autofill |
| 2026-12-21 | AcroForm only in v1. Other kinds later |
| 2026-12-21 | Extraction = structure in code + LLM labels + human review |
| 2026-12-21 | One canonical schema only, with FHIR-aligned names. No per-form, per-clinic mappings |
| 2026-12-21 | New canonical fields are proposed by the LLM and approved in review |
| 2026-12-21 | Values are inserted as is. Mapping expressions are a later milestone, after AWS and before validation |
| 2026-12-21 | In v1 the user ticks checkboxes and radio buttons in the preview |
| 2026-12-21 | Test clinics differ in names and structure but use form-ready values until M4 |
| 2026-12-21 | Global template library only |
| 2026-12-21 | Output is always flattened. Signatures stay blank. Long text shrinks, then continues on an extra page |
| 2026-12-21 | Request details (drug, procedure, diagnosis, urgency) are typed in at fill time, pre-filled where the patient record has them |
| 2026-12-21 | No LLM-drafted clinical text in v1 |
| 2026-12-21 | Nothing about a fill is saved: no PDF, values or edits |
| 2026-12-21 | No login or IP restriction on the first AWS deployment. The URL won't be shared widely |
| 2026-12-21 | Anthropic API for now. Bedrock comes with real-data readiness (M8) |
| 2026-12-21 | Python/FastAPI, React, Terraform |
| 2026-12-21 | Seed data from Faker plus curated code lists |
| 2026-12-21 | Automated tests never call the Anthropic API. Paid calls only come from an explicit command, and only the user runs it |
| 2026-12-21 | M0 done. Canonical schema v0 (51 fields) is seeded now, since the clinic links need it. M1 extends it |
| 2026-12-21 | M1 built. Done once the answer keys are checked by hand and a live `make eval` gives accuracy numbers |
| 2026-12-21 | SeaweedFS replaces MinIO for local S3 storage: MinIO no longer publishes Docker images |
| 2026-12-21 | Review page images are rendered by the API (pypdfium2) instead of PDF.js in the browser |
| 2026-12-21 | Canonical schema v1: 92 fields, from the sample forms. New "provider" category for servicing provider and PCP |
| 2026-12-21 | Answer keys are made by reviewing sample forms in the app. A live eval also records the responses tests replay |
| 2026-12-21 | A template can be marked ready only when every proposed canonical field is approved or rejected |
| 2026-12-22 | M2 built. Done once a user at each clinic fills a reviewed sample form and checks the PDF by hand |
| 2026-12-22 | Filled PDFs are drawn with reportlab in Liberation Sans and merged with pypdf. pikepdf isn't needed |
| 2026-12-22 | Text that doesn't fit at 6pt is cut off with a marker and printed in full (not just the rest) on the continuation sheet |
| 2026-12-22 | The preview shows the record's value next to boxes as a hint. Ticking stays with the user until M4 |
| 2026-12-22 | Typing in a text field also fills other text fields linked to the same canonical field that still match it |
| 2026-12-22 | M3 built. Done once it's deployed to a real account and a tester fills a form at the URL |
| 2026-12-22 | One container on AWS: FastAPI serves the built UI too, so there's no separate static hosting or CloudFront (whose 30 s default origin timeout would cut off ingestion) |
| 2026-12-22 | No custom domain: ECS Express Mode provides the HTTPS URL. Its ALB's idle timeout is raised to 1200 s outside Express Mode. Region us-east-2 |
| 2026-12-22 | Fargate task in public subnets with a public IP, no NAT gateway, to save about $35 a month. Its app port only accepts traffic from inside the VPC |
| 2026-12-22 | Terraform state is local for now: one person deploys |
| 2026-12-22 | A shared password (HTTP basic auth) on the AWS deployment, replacing "no login" from 2026-12-21: bots found the URL within minutes through Certificate Transparency logs. Real login still comes later |
