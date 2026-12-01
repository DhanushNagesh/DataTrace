-- The current version carries the attributes int_postings_seen calls latest. Warn, not error:
-- when a board returns one posting twice in a run with different attributes, int_postings_seen
-- keeps an arbitrary copy (distinct on with no tie-break) and int_posting_versions a fixed one,
-- so the two can disagree without either being wrong about history.
{{ config(severity='warn') }}

select p.posting_key
from {{ ref('int_postings_seen') }} p
join {{ ref('int_posting_versions') }} v
    on v.posting_key = p.posting_key and v.is_current
where row(p.title, p.location, p.salary_min, p.salary_max, p.salary_currency, p.salary_interval)
    is distinct from row(v.title, v.location, v.salary_min, v.salary_max, v.salary_currency, v.salary_interval)
