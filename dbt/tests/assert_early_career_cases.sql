-- Returns the hand-labelled titles the early_career macro gets wrong
select
    title,
    expected_early_career,
    {{ early_career('title') }} as actual_early_career
from {{ ref('early_career_cases') }}
where {{ early_career('title') }} is distinct from nullif(expected_early_career, '')
