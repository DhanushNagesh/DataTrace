-- One row: the headline counts and freshness stamp for the dashboard header. Same query the API
-- used to run per request; doing it here means a visitor reads one row instead of scanning every posting.
-- Posting and role counts sit side by side: open_roles counts a req posted in five cities once.
with roles as (
    select
        r.role_key,
        r.is_open,
        min(coalesce(p.published_at, p.first_seen_at)) as posted_at
    from {{ ref('rpt_postings') }} p
    join {{ ref('fct_job_postings') }} f using (posting_key)
    join {{ ref('fct_roles') }} r on r.role_key = f.role_key
    group by r.role_key, r.is_open
),

postings as (
    select
        count(*) filter (where is_open) as open_postings,
        -- Counted on the board's own publish date, not first_seen_at. first_seen_at is when our
        -- ingest first saw the row, so every posting from a young warehouse looks new and this
        -- headline read 11,285 of 11,285. coalesce matches what the board's NEW badge does for a
        -- source that gives no date, so the count and the badges can't disagree.
        count(*) filter (
            where is_open
              and coalesce(published_at, first_seen_at) >= data_as_of - interval '7 days'
        ) as new_this_week,
        count(distinct company_name) filter (where is_open) as companies,
        count(distinct source) as sources,
        max(data_as_of) as data_as_of
    from {{ ref('rpt_postings') }}
)

select
    postings.*,
    (select count(*) from roles where is_open) as open_roles,
    -- A role is new when its earliest posting is, so a req adding a city this week isn't new
    (select count(*) from roles
     where is_open and posted_at >= postings.data_as_of - interval '7 days') as new_roles_this_week
from postings
