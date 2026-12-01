-- Posting change history and pipeline health, as built by dbt. Read-only. Rows come back from the
-- last statement only, so everything is folded into one result as JSON.
select json_build_object(
    'versions', (
        select json_build_object(
            'postings', count(distinct posting_key),
            'versions', count(*),
            'postings_with_history', count(distinct posting_key) filter (where version > 1),
            'first_valid_from', min(valid_from)::date
        ) from intermediate.int_posting_versions
    ),
    'unfilled_runs', (select count(*) from raw.loaded_runs where boards_ok is null),
    'posting_changes', (select json_agg(c) from marts.rpt_posting_changes c),
    'pipeline_runs', (
        select json_agg(json_build_object(
            'run', run_ts::date, 'status', status, 'attempted', boards_attempted,
            'ok', boards_succeeded, 'empty', boards_empty, 'failed', boards_failed,
            'failed_boards', failed_boards, 'loaded', postings_loaded
        ) order by run_ts) from marts.rpt_pipeline_health
    ),
    'boards_not_ok', (
        select json_agg(json_build_object(
            'board', board_name, 'status', status, 'last_success', last_success_at::date,
            'consecutive_failures', consecutive_failures, 'open', open_postings,
            'error', left(last_error, 120)
        ) order by board_name) from marts.rpt_board_health where status <> 'ok'
    ),
    'board_status_counts', (
        select json_object_agg(status, n)
        from (select status, count(*) as n from marts.rpt_board_health group by 1) s
    )
) as report
