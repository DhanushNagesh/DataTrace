{{ config(
    materialized='incremental',
    unique_key='posting_key',
    incremental_strategy='delete+insert',
    indexes=[{'columns': ['posting_key']}],
) }}

-- One row per contiguous version of a posting's tracked attributes: a new version starts at the
-- first run whose (title, location, pay) differs from the run before it, so A -> B -> A is three
-- versions. valid_to is the next version's valid_from; the current version has none.
--
-- Built from raw observations rather than a snapshot of int_postings_seen, so the whole history
-- can be rebuilt with today's staging macros (infra/backfill.sh with MODEL=int_posting_versions).
--
-- Incremental runs recompute every posting that has new observations, from that posting's
-- existing versions plus the new rows. A version only needs its two endpoints (valid_from and
-- last_observed_at) to stand in for every observation inside it, because those are all equal.
-- So an observation that arrives out of order (observed_at earlier than what is already here)
-- lands between the right endpoints and splits or extends the right version, with no rescan of
-- raw. delete+insert on posting_key, not merge, because a late observation can move a version's
-- valid_from and leave the old row orphaned.

{% set attrs = ['title', 'location', 'salary_min', 'salary_max', 'salary_currency', 'salary_interval'] %}
{% set attr_list = attrs | join(', ') %}

with new_obs as (
    select posting_key, {{ attr_list }}, observed_at, loaded_at
    from {{ ref('stg_job_postings') }}
    where true
    {% if is_incremental() %}
        and loaded_at > (select coalesce(max(loaded_at), '-infinity') from {{ this }})
    {% endif %}
    {% if var('backfill_until', none) %}
        and loaded_at <= '{{ var("backfill_until") }}'::timestamptz
    {% endif %}
),

points as (
    select * from new_obs
    {% if is_incremental() %}
    union all
    select posting_key, {{ attr_list }}, valid_from, loaded_at
    from {{ this }}
    where posting_key in (select posting_key from new_obs)
    union all
    select posting_key, {{ attr_list }}, last_observed_at, loaded_at
    from {{ this }}
    where posting_key in (select posting_key from new_obs)
    {% endif %}
),

-- A board occasionally returns the same posting twice in one run (SmartRecruiters, Oct 27-29).
-- If the copies disagree, the choice has to be the same on every rebuild, hence the md5.
deduped as (
    select distinct on (posting_key, observed_at) *
    from points
    order by posting_key, observed_at, md5(row({{ attr_list }})::text), loaded_at desc
),

flagged as (
    select
        *,
        row({{ attr_list }}) is distinct from lag(row({{ attr_list }}))
            over (partition by posting_key order by observed_at) as starts_version
    from deduped
),

numbered as (
    select
        *,
        count(*) filter (where starts_version)
            over (partition by posting_key order by observed_at) as version
    from flagged
),

versions as (
    select
        posting_key,
        version,
        {{ attr_list }},
        min(observed_at) as valid_from,
        max(observed_at) as last_observed_at,
        max(loaded_at) as loaded_at
    from numbered
    group by posting_key, version, {{ attr_list }}
)

select
    posting_key,
    version::int as version,
    {{ attr_list }},
    valid_from,
    lead(valid_from) over (partition by posting_key order by valid_from) as valid_to,
    last_observed_at,
    lead(valid_from) over (partition by posting_key order by valid_from) is null as is_current,
    -- Per posting, not per version: a version split off by a late observation would otherwise
    -- inherit its parent's loaded_at incrementally but get its own on a full rebuild
    max(loaded_at) over (partition by posting_key) as loaded_at
from versions
