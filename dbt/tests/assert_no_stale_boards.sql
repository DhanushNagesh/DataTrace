-- Boards still in the config that have failed var('stale_board_failures') runs in a row. Warn
-- only: one board's outage shouldn't fail the daily build, and its postings already stay open
-- through it. The warning lands in the dbt log and the Lambda's counts; /status is where a
-- person sees it.
{{ config(severity='warn') }}

select board_name, consecutive_failures, last_success_at, last_error
from {{ ref('rpt_board_health') }}
where status = 'stale'
