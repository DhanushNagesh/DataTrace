-- One row per ingest run in the 30 days up to the latest one: how many boards it tried, how many
-- answered, which failed, and how many raw postings it loaded. A day with no row means the
-- ingest never wrote a manifest (the Lambda itself failed), which this table can't see; the
-- Step Functions failure alarm covers that case.
--
-- Windowed on the latest run rather than now() so a rebuild with no new data changes nothing.
with runs as (
    select run_ts, loaded_at, records
    from {{ source('raw', 'loaded_runs') }}
    where run_ts > (select max(run_ts) from {{ source('raw', 'loaded_runs') }}) - interval '30 days'
),

outcomes as (
    select
        run_ts,
        count(*) as boards_attempted,
        count(*) filter (where ok) as boards_succeeded,
        count(*) filter (where ok and postings = 0) as boards_empty,
        count(*) filter (where not ok) as boards_failed,
        coalesce(
            array_agg(board_name order by board_name) filter (where not ok), '{}'
        ) as failed_boards
    from {{ ref('stg_board_outcomes') }}
    group by run_ts
)

select
    r.run_ts,
    r.loaded_at,
    o.boards_attempted,
    o.boards_succeeded,
    o.boards_empty,
    o.boards_failed,
    o.failed_boards,
    r.records as postings_loaded,
    case
        when o.run_ts is null then 'unknown'
        when o.boards_failed = 0 then 'ok'
        when o.boards_succeeded = 0 then 'failed'
        else 'partial'
    end as status
from runs r
left join outcomes o using (run_ts)
order by r.run_ts
