{#
  Picks one base-pay range out of a Greenhouse pay_input_ranges array and returns it as jsonb
  {min, max, currency, interval}, or null when no range qualifies. Pinned by greenhouse_pay_cases.

  - Cents to dollars.
  - USD only: the sample is US jobs, and a mixed list (US zones plus Canada) must not pick CAD.
  - OTE / on-target ranges are always dropped. Commission, bonus, equity and variable mentions are
    dropped unless the title also says base or "excluding", since "base salary (excluding bonus)"
    is still base pay.
  - A min below $7.25, the federal minimum hourly wage, is a placeholder (MongoDB posts $0.01,
    Anthropic and Relativity $1-2), not pay at any interval.
  - A range whose max is more than 4x its min is a typo (Coinbase 152,405 - 179,300,152); the
    widest legitimate range seen is 3x.
  - Several ranges left over are location tiers. Keep the one with the highest max: it doesn't
    depend on list order (Instacart lists CA/NY last, Robinhood first), and it is the SF/NYC tier
    that single-range companies usually publish, so it compares like for like with other sources.
  - Interval: a whole-word cue in the title, accepted only when the amount agrees with it;
    otherwise magnitude alone, only at the extremes. Whole words because "Dayton, OH" is a tier
    title. Blurbs are ignored: they are boilerplate (Roblox's monthly ranges say "hourly rate").
#}
{% macro greenhouse_pay(ranges) -%}
(
    select jsonb_build_object(
        'min', lo,
        'max', hi,
        'currency', currency,
        'interval', case
            when cue = 'hour' then case when hi <= 500 then 'hour' end
            when cue = 'day' then case when hi <= 5000 then 'day' end
            when cue = 'week' then case when hi <= 20000 then 'week' end
            when cue = 'month' then case when lo >= 1000 and hi <= 100000 then 'month' end
            when cue = 'year' then case when lo >= 10000 then 'year' end
            when hi <= 150 then 'hour'
            when lo >= 20000 then 'year'
        end
    )
    from (
        select
            (r->>'min_cents')::numeric / 100 as lo,
            (r->>'max_cents')::numeric / 100 as hi,
            r->>'currency_type' as currency,
            {{ pay_interval("substring(lower(r->>'title') from '\\y(annual|annually|yearly|year|monthly|month|weekly|week|daily|day|hourly|hour)\\y')") }} as cue
        from jsonb_array_elements(
            case when jsonb_typeof({{ ranges }}) = 'array' then {{ ranges }} else '[]' end
        ) r
        where not (
            r->>'title' ~* '\yote\y|on[- ]target|total target'
            or (
                r->>'title' ~* 'commission|bonus|equity|variable|incentive|total cash'
                and r->>'title' !~* '\ybase\y|exclusive of|excluding'
            )
        )
    ) ranges
    where currency = 'USD' and lo >= 7.25 and hi between lo and 4 * lo
    order by hi desc, lo desc
    limit 1
)
{%- endmacro %}
