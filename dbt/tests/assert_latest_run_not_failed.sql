-- Errors when every board failed in the latest run. That run still writes a manifest, so the
-- pipeline otherwise succeeds on no new data; failing here routes it to the pipeline's SNS alert.
-- One failing board is assert_no_stale_boards' job, at warn severity.
select run_ts, boards_attempted, failed_boards
from {{ ref('rpt_pipeline_health') }}
where run_ts = (select max(run_ts) from {{ ref('rpt_pipeline_health') }})
    and status = 'failed'
