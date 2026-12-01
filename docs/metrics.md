# Where the numbers come from

Every number the README and the site publish, with what produces it and when it was last
checked. Numbers that move daily are not copied here: the row points at the live source instead.
If a number can't be traced to a row in this file, it doesn't belong in the README.

`<api>` is the URL `infra/api.sh` prints (`DATATRACE_API_URL`). AWS commands run as
`AWS_PROFILE=datatrace` in us-east-2; every one used here is a free read. Anything marked
**RDS** runs SQL in the production database through `infra/db_admin.sh` and costs a Lambda
invoke plus load on a `db.t4g.micro`.

## Headline counts (move daily)

| Number | Where it appears | Source | Last seen |
|---|---|---|---|
| Open postings (~10,600) | README intro, `/intelligence` tile | `curl <api>/stats` → `open_postings`, from `marts.rpt_stats` (US location or unrestricted remote, open per `is_open_posting`) | 10,650 on 2026-11-27 |
| New this week | `/intelligence` tile | `/stats` → `new_this_week`: open and `coalesce(published_at, first_seen_at)` within 7 days of `data_as_of` | 940 on 2026-11-27 |
| Companies | `/intelligence` tile | `/stats` → `companies` | 311 on 2026-11-27 |
| Sources | `/intelligence` tile, "six public APIs" | `/stats` → `sources`; also one module per source in `src/datatrace/sources/` | 6 |
| Data as of | `/intelligence` intro | `/stats` → `data_as_of` | 2026-11-27 14:00 UTC |
| Postings per stage | not published | **RDS** `infra/db_admin.sh '{"scripts":["check_data.sql"]}'` | not run for this doc |

Two "open US" populations exist and they differ by about 2%. `/stats` counts US-accessible
postings (US location *or* remote with no region). `infra/check_pay.sql` (branch
`feat/greenhouse-pay`) filters on `is_us` alone, so it saw 10,414 on 2026-11-27 against
10,650 on `/stats`. Quote the `/stats` number as the headline; quote the pay numbers as a share
of the narrower population, which is what they are.

## Role dedup

| Number | Where | Source | Checked |
|---|---|---|---|
| Open roles vs open postings | `/stats` → `open_roles`, `open_postings` (not yet on the site) | `curl <api>/stats` → `open_roles`, `open_postings`, from `marts.rpt_stats`. A role is one company and `dedup_title` (`marts.fct_roles`); breakdowns via **RDS** `check_role_dedup.sql` | 9,235 roles / 10,668 postings (13.4% collapsed) on 2026-11-30 |
| Merge precision | not published | `uv run datatrace-eval-dedup score` over `eval/dedup_labels.csv`: 100 merged pairs (70 exact-title, 30 normalized-only, weighted by stratum) | **pending labels**: sample drawn 2026-11-30, nothing labeled |
| Missed merges | not published | same command: share of 50 sampled same-company pairs one normalized word apart that are labeled one role, scaled to all 3,149 such pairs. A lower bound: misses further apart than one word aren't sampled | **pending labels** |

`seeds/role_dedup_cases.csv` is regression cases chosen to pin the macro, not a sample; never
quote its pass rate as accuracy.

## Boards and sources

| Number | Where | Source | Checked |
|---|---|---|---|
| 75 company boards | README intro and diagram | `python3 -c "import tomllib;c=tomllib.load(open('config/boards.toml','rb'));print(sum(map(len,c.values())))"` | 2026-11-28 |
| Greenhouse 54, Ashby 12, Lever 5, SmartRecruiters 3, Rippling 1 | README Data sources | same, per key | 2026-11-28 |
| RemoteOK returns 99 rows per run, about 60 pass the US filter | README Data sources | local: `select observed_at::date, count(*), count(*) filter (where is_us or is_remote_anywhere) from staging.stg_remoteok__postings group by 1` | 99 / 61–62, local data from 2026-09-17 and 09-18 |
| ~2,000 SmartRecruiters detail requests per run | README Ingest | local: `select ingested_at, count(*) from raw.job_postings where source = 'smartrecruiters' group by 1` (one detail request per posting) | 2,080, local data 2026-09-18 |
| 8 detail requests at a time | README Data sources | `workers=8` in `src/datatrace/http.py` `get_many` | code |

## Run time and Lambda

| Number | Where | Source | Checked |
|---|---|---|---|
| Daily run about 5 minutes | README intro and diagram | `infra/check_runs.sh 14` (Step Functions execution durations) | median 286s, range 208–397s, 13 of 14 succeeded, 2026-11-28 |
| Ingest about 3.5 minutes | README Ingest | `infra/check_runs.sh 14` (ingest REPORT lines) | median 213s, max 327s, 2026-11-28 |
| Ingest 512 MB, 10 minute timeout | README Ingest | `MEMORY`/`TIMEOUT` in `infra/ingest.sh`; live: `aws lambda get-function-configuration --function-name datatrace-ingest` | 512 / 600s, 2026-11-28 |
| Ingest zip about 650K | README Ingest | `infra/build_lambda.sh ingest && ls -l dist/ingest.zip` | 679,428 bytes, built 2026-11-27 |
| dbt Lambda 2 GB, 900s | README dbt | `infra/dbt.sh`; live: `aws lambda get-function-configuration --function-name datatrace-dbt` | 2048 / 900s, 2026-11-28 |
| 805s `int_postings_seen` build, 836s invoke, Oct 22 | README dbt | `aws logs filter-log-events --log-group-name /aws/lambda/datatrace-dbt --start-time <2026-10-22 09:25 UTC ms> --end-time <+20 min> --filter-pattern '"OK created"'` (805.44s), same with `'"REPORT RequestId"'` (836,144 ms). dbt's own total was 820s | 2026-11-28 |
| ~35 days of raw on Oct 22 | README dbt | first raw run 2026-09-17 (`min(ingested_at)` in local `raw.job_postings`, loaded from the same S3 runs) to 2026-10-22 | 2026-11-28 |
| Backfill about 4.5 minutes, under a cent | README dbt | REPORT lines for `datatrace-dbt` on 2026-11-02: eight invokes 22:53–22:57 UTC, 258s billed at 2 GB = 517 GB-s × $0.0000133334 (arm64) ≈ $0.007 | 2026-11-28 |
| 2 dbt threads in prod | README dbt | `threads: 2` in `dbt/profiles.yml` | code |
| Step Functions ~120 of 4,000 free transitions | README Schedule | 3 task states plus retries per run × ~30 runs; `infra/state_machine.json` | estimate, not billed data |
| Load retries 2×, ingest 2× and dbt 1× on service errors, 1 hour run timeout | README Schedule | `Retry` and `TimeoutSeconds` in `infra/state_machine.json` | code |

## API and site

| Number | Where | Source | Checked |
|---|---|---|---|
| Throttle 2 rps / burst 10, `/postings` 1 / 5 | README API | `infra/api.sh`; live: `aws apigatewayv2 get-stage --api-id <id> --stage-name '$default'` | matches, 2026-11-28 |
| 5 minute cache | README API, Frontend | `300` passed to `response()` in `src/datatrace/api.py` `handler`; `REVALIDATE = 300` in `web/lib/api.ts` | code |
| `api_reader`: 5s statement timeout, 10 connections | README API | `infra/db_roles.sql` | code |
| Logos cached a week | README Frontend | `revalidate = 604800` in `web/app/logo/[domain]/route.ts` | code |
| Contrast 4.84:1 and 5.18:1 (light), 6.73:1 (dark) | README Frontend | WCAG relative luminance of `--accent`, `--paper`, `--on-accent` in `web/app/globals.css` | computed 2026-11-28 |
| Five `/intelligence` sections, six families in seniority panel | README, site | `web/app/intelligence/page.tsx` (`roleMix.slice(0, 6)`) | code |
| Pay chart drops families under 20 priced postings | site salary note | `having count(*) >= 20` in `dbt/models/marts/rpt_salary_by_role.sql` | code |
| Pay chart medians and n | site salary chart | `curl <api>/salary-by-role` | moves daily |
| Mart sizes "tens to a few hundred rows" | README data model | local: `select count(*) from marts.rpt_<name>`; the largest is `rpt_seniority_mix` at 97 | local, 2026-09-18 data |
| 46 → 51 tests | removed from README | `uv run pytest --collect-only -q \| tail -1` | 48 on `main`, 51 on this branch, 49 on `feat/greenhouse-pay` |

## Infrastructure and cost

| Number | Where | Source | Checked |
|---|---|---|---|
| RDS `db.t4g.micro`, Postgres 17.11, 20 GB gp3, 1 day backups | README Database | `infra/rds.sh`; live: `aws rds describe-db-instances --db-instance-identifier datatrace` (control plane, doesn't touch the database) | matches, 2026-11-28 |
| RDS about $14/month | README Cost | us-east-2 list price: $0.016/h × 730 + 20 GB × $0.115 = $13.98. Not from billing; the account runs on credits | estimate |
| ECR about $0.10/month | README Cost | `aws ecr describe-images --repository-name datatrace-dbt`: images of ~310 MB × $0.10/GB-month. Lifecycle keeps 2 (`infra/dbt.sh`); 4 were present on 2026-11-28 because expiry runs asynchronously | estimate |
| NAT Gateway would be about $32/month | README Cost | $0.045/h × 730 = $32.85, us-east-2 list price | estimate |
| Five alarms, free under 10 | README Schedule, Cost | `infra/alarms.sh`; live: `aws cloudwatch describe-alarms --query 'MetricAlarms[].AlarmName'` | 5, 2026-11-28 |
| Budget default $25 | README Cost | `LIMIT="${2:-25}"` in `infra/budget.sh` | code |
| VPC 10.20.0.0/16, us-east-2a/b | README Database | `infra/network.sh` | code |
| HTTP API $1 vs REST $3.50 per million, Secrets Manager $0.40/secret | README | AWS list prices | not re-checked |

## Historical numbers (fixed, not re-measurable)

| Number | Where | Source |
|---|---|---|
| "New this week" read 11,285 of 11,285 | README Dates | the bug the comment in `dbt/models/marts/rpt_stats.sql` describes; it predates the `published_at` fix |
| Lever postings listed 4,600 days | README Dates | Palantir migration stamps, described in `dbt/models/staging/stg_lever__postings.sql`; `dbt/tests/assert_no_migration_stamp_dates.sql` now fails the build on any recurrence |

## Pay coverage by role family

Share of open postings with a usable annual USD midpoint (`salary_annual_mid_usd` not null).
Population is open postings with `is_us` true, which is narrower than `/stats` (see above).

Source: **RDS** `infra/db_admin.sh '{"scripts":["check_pay.sql"]}'`. `infra/check_pay.sql` is
on branch `feat/greenhouse-pay` and isn't on `main` until that branch merges. Not re-run for
this doc.

| Slice | Before: 2026-11-27 (Greenhouse pay not parsed) | After: first run after 2026-11-28 06:00 PT |
|---|---|---|
| All open US | 2,511 / 10,414 (24.1%) | TODO: not measured yet |
| Engineering | 1,037 / 3,345 (31.0%) | TODO |
| Product | 79 / 496 (15.9%) | TODO |
| Data Science / ML | 114 / 508 (22.4%) | TODO |
| Data Engineering | 23 / 122 (18.9%) | TODO |
| Data Analytics | 16 / 132 (12.1%) | TODO |
| Greenhouse | 0 / 5,892 (0%) | TODO |
| Ashby | 89.1% | TODO |
| Lever | 61.4% | TODO |
| Rippling | 79.2% | TODO |
| Dropped by the 15k–1M band | 4 rows | TODO |

The before column was measured by the session that wrote `check_pay.sql`. Fill the after
column from the same script once the Greenhouse change has been through a daily run, and record
the date.

When the after column lands, two pieces of site copy go stale and need to change in the same
PR: the salary note on `/intelligence` ("Only Ashby, Lever, Rippling and RemoteOK publish
pay") and the header comment in `dbt/models/marts/rpt_salary_by_role.sql`.

## Classifier accuracy

No accuracy number for `role_family`, `seniority` or the US filter is published yet. When one
is, it comes from `docs/eval_classifiers.md`, generated by `uv run datatrace-eval score
--heldout`, and is quoted as the held-out figure with its interval.

## Numbers removed or corrected on 2026-11-28

| Was | Now | Why |
|---|---|---|
| about 11k open US postings | about 10,600 | `/stats` says 10,650 |
| 76 company boards | 75 plus RemoteOK | `config/boards.toml` has 75; RemoteOK isn't a company board |
| about 4.5 minutes per run | about 5 minutes | median 286s over the last 14 runs |
| pytest (46 tests) | no count | 48 on `main`; a hard-coded count goes stale with every PR |
| around 70 RemoteOK rows pass the US filter | about 60 | 61–62 in the local data |
| ingest has a 5 minute timeout | 10 minutes | `TIMEOUT=600` in `infra/ingest.sh`, and live |
| 805s on Oct 22 | 805s for `int_postings_seen`, 836s for the invoke | the 805s was one model, not the invoke |
| backfill costs ~3 cents | under a cent | ~3 cents was the pre-run estimate in `infra/backfill.sh`; the real run took 258s |
| load and dbt retry twice | load 2×, dbt 1× on service errors only | `infra/state_machine.json` |
| four alarms | five | `datatrace-api-flood` was added |
| throttle 10 rps, burst 20 | 2 rps, burst 10; `/postings` 1 / 5 | `infra/api.sh`, and live |
| light mode only | light and dark | the theme toggle shipped |
| ECR around $0.25/month | about $0.10 | ~310 MB images at $0.10/GB-month |
| "aggregating 11k postings" | "every posting" | the count moves daily |
| `/intelligence` "New this week" hint: "First seen in the last 7 days" | "Posted in the last 7 days" | `rpt_stats` counts on `published_at` and falls back to `first_seen_at` only when a source has no date |
