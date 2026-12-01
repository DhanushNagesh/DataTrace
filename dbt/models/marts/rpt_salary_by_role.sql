-- Annualised USD salary midpoints by role family, one data point per open role. A role posted in
-- several cities often carries a different pay tier per city; it contributes the median of its
-- tiers, so a req listed in five cities doesn't vote five times. SmartRecruiters never publishes
-- structured pay, and about 22 of the 54 Greenhouse boards (Stripe, Lyft, Jane Street...) leave
-- pay_input_ranges empty and put pay in the description text, so those companies are missing here.
-- Greenhouse pay is the highest location tier (see greenhouse_pay), which leans high against
-- single-range sources for postings outside SF/NYC.
with priced as (
    select
        f.role_key,
        {{ role_family_label('r.role_family') }} as role_family,
        p.source,
        p.salary_annual_mid_usd
    from {{ ref('rpt_postings') }} p
    join {{ ref('fct_job_postings') }} f using (posting_key)
    join {{ ref('fct_roles') }} r on r.role_key = f.role_key
    where r.is_open and p.is_open and p.salary_annual_mid_usd is not null
),

roles as (
    select
        role_family,
        percentile_cont(0.5) within group (order by salary_annual_mid_usd) as salary,
        count(*) as postings
    from priced
    group by role_key, role_family
)

select
    role_family,
    count(*) as n,
    (select string_agg(distinct source, ', ') from priced where priced.role_family = roles.role_family)
        as sources,
    round(percentile_cont(0.25) within group (order by salary)) as p25,
    round(percentile_cont(0.5) within group (order by salary)) as median,
    round(percentile_cont(0.75) within group (order by salary)) as p75,
    sum(postings)::int as n_postings
from roles
group by role_family
having count(*) >= 20
order by median desc
