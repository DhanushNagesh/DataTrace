{{ config(indexes=[{'columns': ['posting_key']}]) }}

-- Every version of every posting in fct_job_postings, with what changed from the version before.
-- The only definition of a title or pay change: rpt_posting_changes and rpt_postings read the
-- flags from here rather than restating the rules.
--
-- A pay change needs a range on both sides, in the same currency and interval. Null -> range is
-- not a change: every Greenhouse posting went null -> range on Nov 28 2026 because the ingest
-- started asking for pay_transparency, not because anyone edited a posting. A title change
-- ignores case and surrounding whitespace.
with versions as (
    select
        v.*,
        (coalesce(v.salary_min, v.salary_max) + coalesce(v.salary_max, v.salary_min)) / 2 as pay_mid
    from {{ ref('int_posting_versions') }} v
    where v.posting_key in (select posting_key from {{ ref('fct_job_postings') }})
),

steps as (
    select
        *,
        lag(title) over w as prev_title,
        lag(location) over w as prev_location,
        lag(salary_min) over w as prev_min,
        lag(salary_max) over w as prev_max,
        lag(salary_currency) over w as prev_currency,
        lag(salary_interval) over w as prev_interval,
        lag(pay_mid) over w as prev_mid
    from versions
    window w as (partition by posting_key order by version)
),

flagged as (
    select
        *,
        version > 1 and lower(btrim(title)) <> lower(btrim(prev_title)) as title_changed,
        version > 1
            and pay_mid is not null and prev_mid > 0
            and salary_currency is not distinct from prev_currency
            and salary_interval is not distinct from prev_interval
            and (salary_min, salary_max) is distinct from (prev_min, prev_max) as pay_changed
    from steps
)

select
    posting_key,
    version,
    valid_from,
    valid_to,
    last_observed_at,
    is_current,
    title,
    location,
    salary_min,
    salary_max,
    salary_currency,
    salary_interval,
    pay_mid,
    {{ annual_pay_usd('salary_min', 'salary_max', 'salary_currency', 'salary_interval') }}
        as salary_annual_mid_usd,
    title_changed,
    pay_changed,
    version > 1 and location is distinct from prev_location as location_changed,
    case when pay_changed then 100.0 * (pay_mid - prev_mid) / prev_mid end
        as pay_change_pct
from flagged
