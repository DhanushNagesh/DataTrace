-- Share of open roles by role family, with how much of each bucket is remote and shows pay. A role
-- is one req however many cities it is posted in (fct_roles); postings is the per-posting count,
-- kept so the two can be shown side by side. pct_with_salary mostly tracks source mix (Greenhouse
-- and SmartRecruiters never publish pay), not role.
with open_roles as (
    select
        {{ role_family_label('r.role_family') }} as role_family,
        count(*) as postings,
        -- Remote means the same thing here as rpt_postings.work_mode does: US-remote or
        -- remote-anywhere. Counting is_remote alone would drop postings flagged only as anywhere.
        bool_or(p.is_remote or p.is_remote_anywhere) as is_remote,
        bool_or(p.salary_min is not null) as has_salary
    from {{ ref('fct_roles') }} r
    join {{ ref('fct_job_postings') }} p using (role_key)
    where r.is_open and {{ is_open_posting('p') }}
    group by r.role_key, r.role_family
)

select
    role_family,
    count(*) as roles,
    round(100.0 * count(*) / sum(count(*)) over (), 1) as pct_of_all,
    round(100.0 * count(*) filter (where is_remote) / count(*), 1) as pct_remote,
    round(100.0 * count(*) filter (where has_salary) / count(*), 1) as pct_with_salary,
    sum(postings)::int as postings
from open_roles
group by 1
order by roles desc
