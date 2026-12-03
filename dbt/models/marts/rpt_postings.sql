-- Flat, one-row-per-posting table for Tableau: fct_job_postings with the company name, readable
-- labels and annualised pay joined on, so the workbook needs no joins or calculated business rules.
with postings as (
    select
        f.*,
        c.company_name
    from {{ ref('fct_job_postings') }} f
    join {{ ref('dim_companies') }} c using (company_key)
),

pay_updates as (
    select posting_key, max(valid_from) as pay_changed_at
    from {{ ref('rpt_posting_history') }}
    where pay_changed
    group by posting_key
)

select
    posting_key,
    source,
    company_name,
    title,
    {{ role_family_label('role_family') }} as role_family,
    role_family in ('data_engineering', 'data_science_ml', 'data_analytics') as is_data_role,
    {{ seniority_label('seniority') }} as seniority,
    {{ seniority_rank('seniority') }} as seniority_rank,
    {{ early_career_label('early_career') }} as early_career,
    case
        when is_remote_anywhere then 'Remote (anywhere)'
        when is_remote then 'Remote (US)'
        else 'On-site / hybrid'
    end as work_mode,
    location,
    department,
    {{ annual_pay_usd('salary_min', 'salary_max', 'salary_currency', 'salary_interval') }}
        as salary_annual_mid_usd,
    -- The latest run whose pay range differs from the run before it, by rpt_posting_history's rule
    pay_changed_at,
    url,
    published_at,
    first_seen_at,
    last_seen_at,
    {{ is_open_posting() }} as is_open,
    is_stale,
    round(days_listed::numeric, 1) as days_listed,
    (select max(observed_at) from {{ ref('stg_board_runs') }}) as data_as_of
from postings
left join pay_updates using (posting_key)
