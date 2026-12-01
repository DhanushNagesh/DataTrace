-- Per day and role family: roles open (stock), newly opened and closed (flows), and the
-- week-over-week change in stock. A role opens with its first posting and closes with its last.
-- The *_postings columns are the same counts per posting. Needs a few weeks of daily runs before
-- the trend means anything.
with postings as (
    select
        f.role_key,
        {{ role_family_label('r.role_family') }} as role_family,
        f.first_seen_at::date as opened_on,
        -- First day the posting was gone, assuming daily runs. A posting its board never expires
        -- closes at the staleness cutoff instead, so the stock curve matches the headline count.
        -- least() ignores the null arm for a posting that is still listed.
        least(
            case when f.is_active = false then f.last_seen_at::date + 1 end,
            (coalesce(f.published_at, f.first_seen_at)
                + interval '{{ var("stale_after_days") }} days')::date
        ) as closed_on,
        -- Everything in a board's first run already existed; counting it as opened that day
        -- would make day one look like a hiring boom.
        f.first_seen_at > b.first_run_at as is_new
    from {{ ref('fct_job_postings') }} f
    join {{ ref('fct_roles') }} r using (role_key)
    join (
        select source, board, min(observed_at) as first_run_at
        from {{ ref('stg_board_runs') }}
        group by source, board
    ) b on b.source = f.source and b.board is not distinct from f.board
    where f.source <> 'remoteok'
),

roles as (
    select
        role_family,
        min(opened_on) as opened_on,
        case when bool_or(closed_on is null) then null else max(closed_on) end as closed_on,
        -- New only if none of its postings was already there in its board's first run
        bool_and(is_new) as is_new
    from postings
    group by role_key, role_family
),

days as (
    select generate_series(
        (select min(opened_on) from postings),
        (select max(observed_at)::date from {{ ref('stg_board_runs') }}),
        interval '1 day'
    )::date as day
),

grains as (
    select 'role' as grain, * from roles
    union all
    select 'posting', role_family, opened_on, closed_on, is_new from postings
),

daily as (
    select
        d.day,
        g.role_family,
        count(*) filter (where grain = 'role' and g.opened_on <= d.day and (g.closed_on is null or g.closed_on > d.day)) as open_roles,
        count(*) filter (where grain = 'role' and g.opened_on = d.day and g.is_new) as opened,
        count(*) filter (where grain = 'role' and g.closed_on = d.day) as closed,
        count(*) filter (where grain = 'posting' and g.opened_on <= d.day and (g.closed_on is null or g.closed_on > d.day)) as open_postings,
        count(*) filter (where grain = 'posting' and g.opened_on = d.day and g.is_new) as opened_postings,
        count(*) filter (where grain = 'posting' and g.closed_on = d.day) as closed_postings
    from days d
    cross join grains g
    group by d.day, g.role_family
)

select
    *,
    open_roles - lag(open_roles, 7) over (partition by role_family order by day) as wow_change
from daily
order by role_family, day
