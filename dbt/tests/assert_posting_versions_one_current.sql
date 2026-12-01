-- Every posting has exactly one current version, and it carries the same attributes
-- int_postings_seen reports as latest. The second half catches an incremental run that
-- appended a version without closing the one before it.
with current_versions as (
    select posting_key, count(*) as n, (array_agg(v order by valid_from))[1] as v
    from {{ ref('int_posting_versions') }} v
    where is_current
    group by posting_key
)

select p.posting_key, coalesce(c.n, 0) as current_versions, 'count' as problem
from {{ ref('int_postings_seen') }} p
left join current_versions c using (posting_key)
where coalesce(c.n, 0) <> 1
union all
select p.posting_key, 1, 'attributes differ from int_postings_seen'
from {{ ref('int_postings_seen') }} p
join current_versions c using (posting_key)
where row(p.title, p.location, p.salary_min, p.salary_max, p.salary_currency, p.salary_interval)
    is distinct from row(
        (c.v).title, (c.v).location, (c.v).salary_min, (c.v).salary_max,
        (c.v).salary_currency, (c.v).salary_interval
    )
