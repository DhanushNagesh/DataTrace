-- How much of the open US sample has a usable annual USD salary midpoint, by source and by role
-- family, plus Greenhouse engineering and product on their own. Read-only:
--   infra/db_admin.sh '{"scripts":["check_pay.sql"]}'
-- band_rejected counts rows with USD pay and an interval whose annual midpoint falls outside the
-- 15k-1M band in rpt_postings, i.e. pay we parsed but then threw away.
with p as (
    select
        r.source,
        r.role_family,
        r.salary_annual_mid_usd,
        f.salary_min,
        f.salary_currency,
        f.salary_interval
    from marts.rpt_postings r
    join marts.fct_job_postings f using (posting_key)
    where r.is_open and f.is_us
),

slices as (
    select 'all' as slice, * from p
    union all
    select 'source: ' || source, * from p
    union all
    select 'family: ' || role_family, * from p
    union all
    select 'greenhouse: ' || role_family, * from p
    where source = 'greenhouse' and role_family in ('Engineering', 'Product')
)

select
    slice,
    count(*) as open_us,
    count(*) filter (where salary_min is not null) as any_pay,
    count(*) filter (where salary_min is not null and salary_interval is null) as no_interval,
    count(*) filter (
        where salary_currency = 'USD' and salary_min > 0 and salary_interval is not null
            and salary_annual_mid_usd is null
    ) as band_rejected,
    count(salary_annual_mid_usd) as usable,
    round(100.0 * count(salary_annual_mid_usd) / count(*), 1) as pct_usable,
    percentile_cont(0.5) within group (order by salary_annual_mid_usd)::int as median_usd
from slices
group by slice
order by slice = 'all' desc, slice
