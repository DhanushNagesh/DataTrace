-- Every posting has exactly one current version. Catches an incremental run that appended a
-- version without closing the one before it.
select p.posting_key, count(v.posting_key) as current_versions
from {{ ref('int_postings_seen') }} p
left join {{ ref('int_posting_versions') }} v
    on v.posting_key = p.posting_key and v.is_current
group by p.posting_key
having count(v.posting_key) <> 1
