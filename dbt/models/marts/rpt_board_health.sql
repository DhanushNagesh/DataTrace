-- One row per board any run has attempted: when it last answered, how many runs in a row it has
-- failed since, and how many of its postings are open now. A board that comes back after an
-- outage resets consecutive_failures to 0 on its first good run; its postings stay open through
-- the outage because is_active compares against the board's own latest run (stg_board_runs).
with outcomes as (
    select * from {{ ref('stg_board_outcomes') }}
),

latest_run as (
    select max(run_ts) as run_ts from outcomes
),

boards as (
    select
        board_name,
        source,
        board,
        max(run_ts) as last_attempted_at,
        max(run_ts) filter (where ok) as last_success_at,
        max(run_ts) filter (where ok and postings > 0) as last_nonempty_at,
        (array_agg(error order by run_ts desc) filter (where not ok))[1] as last_error
    from outcomes
    group by board_name, source, board
),

streaks as (
    select
        b.board_name,
        count(*) filter (
            where not o.ok and o.run_ts > coalesce(b.last_success_at, '-infinity')
        ) as consecutive_failures
    from boards b
    join outcomes o using (board_name)
    group by b.board_name
),

open_postings as (
    select concat_ws('/', source, board) as board_name, count(*) as open_postings
    from {{ ref('fct_job_postings') }}
    where {{ is_open_posting() }}
    group by 1
)

select
    b.board_name,
    b.source,
    b.board,
    b.last_attempted_at,
    b.last_success_at,
    b.last_nonempty_at,
    s.consecutive_failures,
    b.last_error,
    coalesce(p.open_postings, 0) as open_postings,
    case
        when b.last_attempted_at < l.run_ts then 'not_attempted'
        when s.consecutive_failures >= {{ var('stale_board_failures') }} then 'stale'
        when s.consecutive_failures > 0 then 'failing'
        else 'ok'
    end as status
from boards b
join streaks s using (board_name)
cross join latest_run l
left join open_postings p using (board_name)
order by b.board_name
