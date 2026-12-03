-- Versions are numbered 1..n in time order and each one ends exactly where the next begins.
with ordered as (
    select
        posting_key,
        version,
        valid_to,
        row_number() over (partition by posting_key order by valid_from) as expected_version,
        lead(valid_from) over (partition by posting_key order by valid_from) as next_valid_from
    from {{ ref('int_posting_versions') }}
)

select * from ordered
where version <> expected_version
    or valid_to is distinct from next_valid_from
