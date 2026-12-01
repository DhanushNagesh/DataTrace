-- Returns the hand-labelled title pairs that dedup_title merges or splits wrongly
select
    company,
    title_a,
    title_b,
    should_merge,
    {{ dedup_title('title_a') }} as dedup_a,
    {{ dedup_title('title_b') }} as dedup_b
from {{ ref('role_dedup_cases') }}
where ({{ dedup_title('title_a') }} = {{ dedup_title('title_b') }}) != should_merge
