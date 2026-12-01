-- How long roles stay up before closing, by role family. A role closes when its last posting does,
-- so a req that drops one city early isn't counted as closing fast. Only closed roles count, so
-- early on this is biased toward roles that fill (or get pulled) fast; the slow ones haven't closed.
select
    {{ role_family_label('role_family') }} as role_family,
    count(*) as closed_roles,
    round(percentile_cont(0.5) within group (order by days_listed)::numeric, 1) as median_days,
    round(percentile_cont(0.9) within group (order by days_listed)::numeric, 1) as p90_days,
    sum(n_postings)::int as closed_postings
from {{ ref('fct_roles') }}
-- Stale roles are excluded rather than counted as closing at the cutoff: we never saw them close,
-- and a seven-year days_listed would drag the median and p90 for its whole family. not is_open
-- drops a role whose only other posting is on RemoteOK, which never reports a close.
where is_active = false and not is_open and not is_stale
group by 1
order by median_days
