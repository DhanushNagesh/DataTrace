# Labeling guide

You are labeling `eval/role_labels_todo.csv`, a sample of real postings, so that the
`role_family`, `seniority` and US-location classifiers can be scored against a human. Label blind:
don't look at what the pipeline predicted for a row (`rpt_postings`, the site, the manifest) until
the whole file is done. If you peek, the set stops measuring the classifier and starts measuring
how well you agree with it.

## How to fill the file

1. Copy `eval/role_labels_todo.csv` to `eval/role_labels.csv` and fill the copy. The scorer reads
   `role_labels.csv`; the todo file stays as the untouched sample.
2. Fill `role_family`, `seniority` and `is_us` on every row, and `engineering_subfamily` on rows
   you labeled `engineering`. Leave `engineering_subfamily` blank otherwise.
3. Use exactly the values listed below, lowercase. The scorer rejects anything else and tells you
   which row.
4. Title and department decide most rows. Open the `url` when they don't, and say what you saw in
   `notes` (a dead link is fine to note too; label from the title in that case).
5. Don't open `eval/sample_manifest.csv` while labeling. Its stratum column is the pipeline's
   prediction.

## role_family

What the job is, as a reader of the dashboard would want it counted. Label the job, not the
words: "Product Analyst" is an analytics job even though it says product. First family that fits
in this order wins when two seem to apply: the data families, product, sales_success, marketing,
design, engineering, then the rest.

**engineering.** People who build and run software or hardware: software, backend, frontend,
mobile, infrastructure, SRE, DevOps, security engineering, QA/SDET, embedded and firmware,
hardware, and engineering managers of those teams. "Member of Technical Staff" is engineering
unless the title or the posting says research (then `data_science_ml` if it is ML research, as
at most AI labs; read the posting). "Software Engineer, ML Platform" or "ML Infrastructure
Engineer" is engineering: the job is the platform, not the models. Technical writers count here,
as do solutions architects whose posting is about building internal systems. A "Forward Deployed
Engineer" is sales_success when the posting is customer-facing delivery, engineering when it is
product engineering embedded with customers; read it.

**data_engineering.** Builds and owns data pipelines, warehouses and data platforms: data
engineer, analytics engineer, BI engineer, ETL developer, data platform engineer. A "Software
Engineer, Data Platform" whose posting is about the warehouse and pipelines is data_engineering;
one about general backend services is engineering.

**data_science_ml.** Builds models or does statistical and ML research: data scientist, ML
engineer, applied scientist, research scientist, ML/AI researcher, quant researcher. ML Engineer
vs SWE on an ML platform: if the job trains, evaluates or ships models it is data_science_ml; if
it builds the serving, training infrastructure or tooling others use, it is engineering (with
subfamily `ml`). "AI Engineer" who builds LLM features into a product is the hard case: label
data_science_ml only if the posting is mostly about models and evals, else engineering.

**data_analytics.** Answers business questions with data: data analyst, product analyst,
business intelligence analyst, analytics manager, insights, marketing/growth analyst whose job is
the analysis. Product Analyst is always data_analytics, never product. An "Analyst" with no data
flavour (financial analyst, tax analyst, payroll analyst, credit analyst) is corporate or
operations_support, not data_analytics.

**product.** Owns what gets built: product manager, product owner, group PM, head of product,
director/VP of product, product lead, PM intern. Technical Program Manager (TPM) is **not**
product: it is operations_support, because it runs delivery across teams rather than owning the
product (same for "Program Manager" and "Project Manager"). Product Marketing Manager is
marketing. Product Designer is design. Product Operations is operations_support. "Product
Manager, Growth" or "Product Manager, Partnerships" is still product: the qualifier is the
product area, not the job.

**sales_success.** Sells, expands or retains customers: account executive, SDR/BDR, sales
manager, customer success, account manager, partnerships, business development, solutions
engineer, sales engineer, pre-sales, solutions consultant, implementation and professional
services consultants, technical account manager. Solutions Engineer is always sales_success even
though it says engineer.

**marketing.** Marketing, product marketing, growth marketing, brand, content, comms and PR,
social, SEO, demand gen, events, developer relations when it sits in marketing.

**design.** Product, UX, UI, visual, brand and motion designers, UX researchers, design
managers. Not "design engineer" in hardware (engineering) and not interior or fashion design at a
retailer (other).

**corporate.** Finance, accounting, tax, legal, people/HR, recruiting, compliance, audit,
executive and administrative assistants, corporate development, workplace and facilities admin.

**operations_support.** Business and strategy operations, program and project management (TPM
included), customer support and service, IT support/helpdesk, supply chain, logistics,
procurement, trust & safety, revenue operations, manufacturing and field service.

**healthcare.** Clinical roles: nurses, physicians, therapists, pharmacists, care coordinators,
medical assistants. A software engineer at a health company is engineering.

**hospitality_fitness.** Frontline gym, spa, restaurant and hotel roles: trainers, instructors,
front desk, housekeeping, kitchen. A gym chain's marketing manager is marketing.

**other.** Everything that fits none of the above (retail store associates, drivers,
warehouse, teachers, scientists in wet labs, internships with no stated function). Use it rather
than forcing a fit.

## engineering_subfamily

Only for rows labeled `engineering`. Pick the one the posting is mostly about.

| Value | Covers |
|---|---|
| `backend` | APIs, services, distributed systems, databases from the user side |
| `frontend` | web UI, React, design systems |
| `fullstack` | says full stack, or clearly both |
| `mobile` | iOS, Android, React Native |
| `infra_platform` | infrastructure, SRE, DevOps, platform, cloud, developer productivity, build/CI |
| `security` | security engineering, AppSec, detection, offensive security |
| `ml` | ML platform, ML infrastructure, serving and training systems (not modeling, which is data_science_ml) |
| `embedded` | embedded, firmware, hardware, robotics, electrical, mechanical |
| `other` | QA/SDET, technical writers, engineering managers with no stated area, "Software Engineer" with nothing else to go on |

Nothing reads this column yet. It is for a later split of engineering into sub-families.

## seniority

The level the **title** states, because that is all the classifier reads and what the dashboard
claims to show. Don't infer a level from years of experience in the posting body; if the title
says nothing, it is `unspecified`.

| Value | Title says |
|---|---|
| `intern` | intern, internship, co-op, apprentice |
| `entry` | junior, jr, entry level, associate (as a level: "Associate Product Manager", "Associate, Strategy"), new grad, I / 1, graduate program |
| `mid` | II / 2, mid-level, intermediate |
| `senior` | senior, sr, III / IV |
| `manager` | manages people: engineering manager, manager of X team, "Manager, Sales". Not an individual-contributor "<thing> Manager" (product, program, project, account, marketing, brand, content, community, partner, customer success manager), which is `unspecified` unless another level word is present ("Senior Product Manager" is `senior`) |
| `staff_plus` | staff, principal, distinguished, fellow, lead (as a title word: "Lead Engineer", "Tech Lead") |
| `director_plus` | director, head of, VP, SVP, EVP, chief, C-level |
| `unspecified` | none of the above |

When a title has two levels, take the higher: "Senior Manager" is `manager`, "Senior Director" is
`director_plus`, "Staff Engineer II" is `staff_plus`. "Associate Director" is `director_plus`.
"Lead" in "Lead Generation" or "Sales Lead" as a lead (prospect) is not a level.

## is_us

`true` if someone living in the US could take this job from a US location: any listed location
is in the US, or the posting is remote with no region restriction, or remote and explicitly open
to the US. `false` if every location is outside the US, or it is remote but restricted to other
regions ("Remote - EMEA", "Remote, Canada"). Multi-location postings with one US city are `true`.
Puerto Rico and other US territories count as US. When the location string is ambiguous
("Remote", "Hybrid", "N/A", "Multiple locations"), open the posting and look; if it still says
nothing, label `true` for plain "Remote" and note it.

This is what the pipeline's US gate is meant to decide (US location or unrestricted remote), so
label the gate, not just whether the string names a US place.

## The split

Rows are split into `dev` and `heldout` by company in `eval/sample_manifest.csv`, about a third of
companies in dev. Every row from a company is in the same split, so a fix tuned on one company's
title conventions can't leak into the held-out score.

- `dev` is for looking at misses and trying macro changes.
- `heldout` is scored once, after labeling, and never looked at for tuning. If a macro changes
  after the held-out results have been seen, write it in the log below with the date and what
  changed. Every held-out number after that point is optimistic and the doc has to say so.

Scoring, against local Docker Postgres only (the script refuses any other host):

    uv run datatrace-eval score              # dev only; run as often as you like
    uv run datatrace-eval score --heldout    # adds held-out; run once, when labeling is done

Each `--heldout` run is appended to `eval/heldout_log.csv` with the commit of `dbt/macros`, and
the report warns in bold when the macros have changed since the first held-out run. Commit that
log file. `uv run datatrace-eval sample --force` redraws the sample; don't, once labeling has
started.

### Held-out log

| Date | Event |
|---|---|
| 2026-11-28 | Sample drawn and split. No labels yet, held-out not yet scored. |

## Role dedup pairs (`eval/dedup_labels_todo.csv`)

Separate set, drawn by `uv run datatrace-eval-dedup sample`. Each row is two open postings from
one company. Copy the file to `eval/dedup_labels.csv` and set `same_role` to `y` or `n`. The file
doesn't say whether the pipeline merged the pair; `eval/dedup_manifest.csv` does, so don't open it
until labeling is done.

`y` means one opening process listed more than once: the same title posted per city, per remote
region, or under a second req number, and cosmetic differences (dash vs comma, "&" vs "and", a
city or "Remote" tacked on). Label `y` even if the company may hire more than one person into it.

`n` means a candidate would apply to them separately: a different level (II vs III, Senior vs
none), team or product area, specialization (Backend vs Frontend, iOS vs Android), language
requirement, shift, or internship cohort. A named sales territory ("East", "Public Sector -
Federal") is `n`; a territory that is only a city ("Account Executive - Denver") is `y`.

When the titles alone don't settle it, open both URLs. Note anything ambiguous in `notes`.

    uv run datatrace-eval-dedup score
