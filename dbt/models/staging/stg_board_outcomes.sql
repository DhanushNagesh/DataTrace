-- One row per board per ingest run that attempted it, from the run manifest kept in
-- raw.loaded_runs. Unlike stg_board_runs, a failed board is a row here (ok = false) rather than
-- a missing one, and a board that answered with no postings is ok with postings = 0.
-- Runs loaded before the manifest columns existed have no rows until the loader fills them.
with runs as (
    select run_ts, loaded_at, boards_ok, boards_failed
    from {{ source('raw', 'loaded_runs') }}
),

outcomes as (
    select run_ts, loaded_at, key as name, true as ok, value::int as postings, null as error
    from runs, jsonb_each_text(boards_ok)
    union all
    select run_ts, loaded_at, key, false, null, value
    from runs, jsonb_each_text(boards_failed)
),

parsed as (
    select
        run_ts,
        loaded_at,
        name as board_name,
        split_part(name, '/', 1) as source,
        -- RemoteOK is one feed with no board, matching raw.job_postings.board
        nullif(substr(name, length(split_part(name, '/', 1)) + 2), '') as board,
        ok,
        postings,
        error
    from outcomes
)

select * from parsed
where {{ not_retired_board() }}
