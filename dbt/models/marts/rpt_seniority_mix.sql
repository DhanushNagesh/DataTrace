-- Seniority mix within each role family, over open roles: each row is a share of its own family,
-- not of all roles. postings is the per-posting count for the same cell.
with open_roles as (
    select
        {{ role_family_label('r.role_family') }} as role_family,
        {{ seniority_label('r.seniority') }} as seniority,
        {{ seniority_rank('r.seniority') }} as seniority_rank,
        count(*) as postings
    from {{ ref('fct_roles') }} r
    join {{ ref('fct_job_postings') }} p using (role_key)
    where r.is_open and {{ is_open_posting('p') }}
    group by r.role_key, r.role_family, r.seniority
)

select
    role_family,
    seniority,
    seniority_rank,
    count(*) as roles,
    round(100.0 * count(*) / sum(count(*)) over (partition by role_family), 1) as pct_of_family,
    sum(postings)::int as postings
from open_roles
group by role_family, seniority, seniority_rank
order by role_family, seniority_rank
