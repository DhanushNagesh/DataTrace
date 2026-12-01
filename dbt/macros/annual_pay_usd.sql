{# Annualised USD midpoint of a pay range, or null when it isn't USD or lands outside the 15k-1M
   band, where the interval is almost always mislabelled (an annual figure tagged monthly). #}
{% macro annual_pay_usd(min, max, currency, interval) -%}
    case
        when {{ currency }} = 'USD' and {{ min }} > 0
            and ({{ min }} + coalesce({{ max }}, {{ min }})) / 2 * {{ pay_periods(interval) }}
                between 15000 and 1000000
        then round(({{ min }} + coalesce({{ max }}, {{ min }})) / 2 * {{ pay_periods(interval) }})
    end
{%- endmacro %}

{% macro pay_periods(interval) -%}
    case {{ interval }}
        when 'year' then 1
        when 'month' then 12
        when 'week' then 52
        when 'day' then 260
        when 'hour' then 2080
    end
{%- endmacro %}
