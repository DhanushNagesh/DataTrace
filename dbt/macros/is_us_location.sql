{#
  Heuristic US classifier for free-text locations. True if any part of a multi-location
  string looks American. Postgres regex: \y is a word boundary (\b means backspace).
  Place lists live in us_places.sql. Atlanta and ", GA" cover Georgia, which the state list omits.
  Known cases live in seeds/us_location_cases.csv and are checked by tests/assert_us_location_cases.sql.
#}
{% macro is_us_location(expr) -%}
    coalesce(
        {{ expr }} ~* '\y(united states|u\.s\.a?\.?)'
        or {{ expr }} ~ '\y(US|USA)\y'
        -- Strip foreign addresses whose country code is also a state code first:
        -- "Toronto, ON, CA" (not California), "Berlin, DE" (not Delaware), "Buenos Aires, AR" (not Arkansas)
        or regexp_replace(
            {{ expr }},
            ',\s*(ON|BC|AB|QC|NS|MB|SK|NB|NL|PE),\s*CA\y|\y(berlin|hamburg|munich|frankfurt|cologne|buenos aires),\s*(DE|AR)\y',
            '', 'gi'
        )
            ~ ',\s*({{ us_state_codes() }})\y'
        or {{ expr }} ~* '\y({{ us_state_names() }})\y'
        or {{ expr }} ~* '\y({{ us_city_names() }})\y',
        false
    )
{%- endmacro %}
