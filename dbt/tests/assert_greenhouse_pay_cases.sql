-- Returns the hand-labelled pay_input_ranges cases the greenhouse_pay macro gets wrong
with parsed as (
    select *, {{ greenhouse_pay('pay_input_ranges') }} as pay
    from {{ ref('greenhouse_pay_cases') }}
)

select case_name, pay, expected_min, expected_max, expected_currency, expected_interval
from parsed
where (pay->>'min')::numeric is distinct from expected_min
    or (pay->>'max')::numeric is distinct from expected_max
    or pay->>'currency' is distinct from expected_currency
    or pay->>'interval' is distinct from expected_interval
