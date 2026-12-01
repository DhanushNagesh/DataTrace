-- The dashboard marts as one JSON row, for before/after comparisons around a deploy. Read-only.
--   infra/db_admin.sh '{"scripts":["check_marts.sql"]}'
select json_build_object(
    'stats', (select row_to_json(s) from marts.rpt_stats s),
    'role_mix', (select json_agg(r) from marts.rpt_role_mix r),
    'time_to_close', (select json_agg(t) from marts.rpt_time_to_close t),
    'salary', (select json_agg(s) from marts.rpt_salary_by_role s),
    'daily_flow', (select json_agg(f) from marts.rpt_daily_flow f
                   where day > (select max(day) from marts.rpt_daily_flow) - 8)
) as report
