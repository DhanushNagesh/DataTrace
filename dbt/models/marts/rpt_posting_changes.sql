-- How often postings are edited after the pipeline first sees them, per role family plus an
-- 'All' row. Measurement only; nothing on the site reads the repost columns.
--
-- A pay change needs a range on both sides, in the same currency and interval. Null -> range is
-- not a change: every Greenhouse posting went null -> range on Nov 28 2026 because the ingest
-- started asking for pay_transparency, not because anyone edited a posting. A title change
-- ignores case and surrounding whitespace. Location changes are tracked in int_posting_versions
-- but not counted here; multi-location strings reorder too easily to mean anything.
--
-- Shares are of postings seen in at least two runs (pay: priced in at least two runs), since a
-- posting seen once can't change. They still understate edits on postings already live when
-- ingestion started, and on short-lived postings, which had less time to be watched.
with postings as (
    select
        posting_key,
        role_key,
        role_family,
        source,
        times_seen,
        coalesce(published_at, first_seen_at) as posted_at
    from {{ ref('fct_job_postings') }}
),

steps as (
    select
        v.*,
        lag(v.title) over w as prev_title,
        lag(v.salary_min) over w as prev_min,
        lag(v.salary_max) over w as prev_max,
        lag(v.salary_currency) over w as prev_currency,
        lag(v.salary_interval) over w as prev_interval,
        (coalesce(v.salary_min, v.salary_max) + coalesce(v.salary_max, v.salary_min)) / 2 as mid,
        (coalesce(lag(v.salary_min) over w, lag(v.salary_max) over w)
            + coalesce(lag(v.salary_max) over w, lag(v.salary_min) over w)) / 2 as prev_mid
    from {{ ref('int_posting_versions') }} v
    join postings using (posting_key)
    window w as (partition by v.posting_key order by v.version)
),

changes as (
    select
        posting_key,
        version,
        valid_from,
        mid,
        prev_mid,
        last_observed_at,
        version > 1 and lower(btrim(title)) <> lower(btrim(prev_title)) as title_change,
        version > 1
            and mid is not null and prev_mid > 0
            and salary_currency is not distinct from prev_currency
            and salary_interval is not distinct from prev_interval
            and (salary_min, salary_max) is distinct from (prev_min, prev_max) as pay_change
    from steps
),

per_posting as (
    select
        p.posting_key,
        p.role_family,
        p.times_seen >= 2 as tracked,
        -- Priced in two different runs: the earliest priced version started before the last
        -- priced observation
        coalesce(
            max(c.last_observed_at) filter (where c.mid is not null)
                > min(c.valid_from) filter (where c.mid is not null),
            false
        ) as pay_tracked,
        bool_or(c.title_change) as title_changed,
        bool_or(c.pay_change) as pay_changed,
        extract(epoch from
            min(c.valid_from) filter (where c.title_change or c.pay_change) - min(p.posted_at)
        ) / 86400 as days_to_first_change
    from postings p
    join changes c using (posting_key)
    group by p.posting_key, p.role_family, p.times_seen
),

pay_events as (
    select
        p.role_family,
        100.0 * (c.mid - c.prev_mid) / c.prev_mid as pct_change
    from changes c
    join postings p using (posting_key)
    where c.pay_change
),

-- A repost: a role (fct_roles' company + normalized title) whose every posting had dropped off
-- its board comes back within 30 days under a posting id it didn't have before. A posting that
-- drops out and returns under the same id is one interval here and never counts. RemoteOK is
-- left out because its postings never close.
role_postings as (
    select
        p.role_key,
        p.first_seen_at,
        max(p.last_seen_at) over (
            partition by p.role_key order by p.first_seen_at, p.posting_key
            rows between unbounded preceding and 1 preceding
        ) as prev_last_seen_at
    from {{ ref('fct_job_postings') }} p
    where p.source <> 'remoteok'
),

reposts as (
    select r.role_family, count(*) as reposts, count(distinct rp.role_key) as roles_reposted
    from role_postings rp
    join {{ ref('fct_roles') }} r using (role_key)
    where rp.first_seen_at > rp.prev_last_seen_at
        and rp.first_seen_at <= rp.prev_last_seen_at + interval '30 days'
    group by grouping sets ((r.role_family), ())
),

families as (
    select
        role_family,
        count(*) filter (where tracked) as postings_tracked,
        count(*) filter (where tracked and title_changed) as title_changed,
        count(*) filter (where pay_tracked) as postings_pay_tracked,
        count(*) filter (where pay_tracked and pay_changed) as pay_changed,
        percentile_cont(0.5) within group (order by days_to_first_change)
            as median_days_to_first_change
    from per_posting
    group by grouping sets ((role_family), ())
),

pay as (
    select
        role_family,
        count(*) as pay_changes,
        count(*) filter (where pct_change > 0) as pay_raises,
        percentile_cont(0.5) within group (order by pct_change) as median_pay_change_pct
    from pay_events
    group by grouping sets ((role_family), ())
)

select
    case when f.role_family is null then 'All' else {{ role_family_label('f.role_family') }} end
        as role_family,
    f.postings_tracked,
    f.title_changed,
    round(100.0 * f.title_changed / nullif(f.postings_tracked, 0), 2) as pct_title_changed,
    f.postings_pay_tracked,
    f.pay_changed,
    round(100.0 * f.pay_changed / nullif(f.postings_pay_tracked, 0), 2) as pct_pay_changed,
    coalesce(pay.pay_changes, 0) as pay_changes,
    round(100.0 * pay.pay_raises / nullif(pay.pay_changes, 0), 1) as pct_pay_changes_up,
    round(pay.median_pay_change_pct::numeric, 1) as median_pay_change_pct,
    round(f.median_days_to_first_change::numeric, 1) as median_days_to_first_change,
    coalesce(r.reposts, 0) as reposts,
    coalesce(r.roles_reposted, 0) as roles_reposted
from families f
left join pay on pay.role_family is not distinct from f.role_family
left join reposts r on r.role_family is not distinct from f.role_family
order by f.role_family is null desc, f.postings_tracked desc
