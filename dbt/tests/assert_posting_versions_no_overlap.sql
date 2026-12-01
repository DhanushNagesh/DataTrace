-- No two versions of one posting cover the same instant, and each version's own span is ordered.
select a.posting_key, a.version, b.version as overlaps_version
from {{ ref('int_posting_versions') }} a
join {{ ref('int_posting_versions') }} b
    on b.posting_key = a.posting_key
    and b.version > a.version
    and b.valid_from < coalesce(a.valid_to, 'infinity')
union all
select posting_key, version, null
from {{ ref('int_posting_versions') }}
where last_observed_at < valid_from or last_observed_at >= coalesce(valid_to, 'infinity')
