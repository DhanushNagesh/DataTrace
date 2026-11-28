-- Annualised USD salary midpoints by role family. SmartRecruiters never publishes structured pay,
-- and about 22 of the 54 Greenhouse boards (Stripe, Lyft, Jane Street...) leave pay_input_ranges
-- empty and put pay in the description text, so those companies are missing here. Greenhouse
-- pay is the highest location tier (see greenhouse_pay), which leans high against single-range
-- sources for postings outside SF/NYC.
select
    role_family,
    count(*) as n,
    string_agg(distinct source, ', ') as sources,
    round(percentile_cont(0.25) within group (order by salary_annual_mid_usd)) as p25,
    round(percentile_cont(0.5) within group (order by salary_annual_mid_usd)) as median,
    round(percentile_cont(0.75) within group (order by salary_annual_mid_usd)) as p75
from {{ ref('rpt_postings') }}
where is_open and salary_annual_mid_usd is not null
group by role_family
having count(*) >= 20
order by median desc
