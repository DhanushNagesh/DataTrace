-- One row per logical role: the postings fct_job_postings shares a role_key across, usually one
-- req listed once per city. A role is open while any of its postings is open and closes when the
-- last one does.
select
    role_key,
    company_key,
    -- Shortest title is usually the one without a location tacked on
    (array_agg(title order by length(title), title))[1] as title,
    min(dedup_title) as dedup_title,
    mode() within group (order by role_family) as role_family,
    mode() within group (order by seniority) as seniority,
    mode() within group (order by early_career) as early_career,
    count(*) as n_postings,
    count(*) filter (where {{ is_open_posting() }}) as n_open_postings,
    array_agg(distinct location order by location) filter (where location is not null) as locations,
    string_agg(distinct source, ', ' order by source) as sources,
    bool_or(is_remote or is_remote_anywhere) as is_remote,
    bool_or(is_active) as is_active,
    -- RemoteOK never reports a close, so its copy of an ATS job would hold the role open after the
    -- company's own board drops it. When any posting comes from another source, those decide.
    coalesce(
        bool_or({{ is_open_posting() }}) filter (where source <> 'remoteok'),
        bool_or({{ is_open_posting() }})
    ) as is_open,
    min(published_at) as first_published_at,
    min(first_seen_at) as first_seen_at,
    max(last_seen_at) as last_seen_at,
    extract(epoch from max(last_seen_at) - min(coalesce(published_at, first_seen_at))) / 86400
        as days_listed,
    -- Same cutoff as fct_job_postings.is_stale, on the role's whole lifetime
    extract(epoch from max(last_seen_at) - min(coalesce(published_at, first_seen_at))) / 86400
        > {{ var('stale_after_days') }} as is_stale
from {{ ref('fct_job_postings') }}
group by role_key, company_key
