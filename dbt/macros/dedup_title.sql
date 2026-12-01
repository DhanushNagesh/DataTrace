{#
  Normalizes a job title so one req posted per city collapses to one key: "Software Engineer,
  Backend - New York" and "Software Engineer, Backend (San Francisco)" both become
  "software engineer backend". Exact match on the result is the whole dedup rule; no fuzzy
  matching, because a false merge ("Engineer II" into "Engineer III") is worse for market counts
  than a missed one.

  A segment is dropped only when every word in it is a US place, a US token or a remote/hybrid
  tag. Segments are delimited by punctuation, so "Data Engineer, GTM" keeps its team, "US
  Government" keeps "US" (it is followed by a word, not a delimiter) and "South Texas" or "US West"
  survive whole: "south" and "west" are sales territories, not places this macro knows. State codes
  count only after a city ("Austin, TX"), since a bare "ME" or "PA" is as likely a discipline.

  Req IDs go too: R1234 / JR1234 / Req #1234 / Job ID 1234, a #123 tag, or a bare 5+ digit number.
  Four-digit bare numbers stay because they are years ("Summer 2027" is a different cohort).
  Then punctuation collapses to spaces and & reads as "and", so "Backend - X" and "Backend, X"
  match. Seniority, level numerals and specialization words are never touched.

  Cases live in seeds/role_dedup_cases.csv and are checked by tests/assert_role_dedup_cases.sql.
#}
{% macro dedup_title(title) -%}
{%- set place -%}
(?:remote|hybrid|on-?site|in-?office|anywhere|nationwide|united states(?: of america)?|u\.?s\.?a?\.?|{{ us_state_names() }}|{{ us_city_names() }}|new york city|washington,? d\.?c\.?|sf|ny|dc|fort worth|brooklyn)(?:,?\s*(?:{{ us_state_codes() | lower }})\y)?
{%- endset -%}
{%- set places -%}
(?:(?:hybrid\s+)?based\s+in\s+)?{{ place }}(?:\s*(?:/|&|\+|,|-|–|—|\yor\y|\yand\y)\s*{{ place }})*(?:\s+(?:area|based|metro))?
{%- endset -%}
coalesce(nullif(trim(regexp_replace(regexp_replace(regexp_replace(
    regexp_replace(regexp_replace(regexp_replace(regexp_replace(
        lower({{ title }}),
        '[(\[]?\s*(?:\y(?:r|jr|req(?:uisition)?|job\s*id|id)\s*[-#:]?\s*\d{3,}|#\s*\d{3,}|\y\d{5,})\y\s*[)\]]?', ' ', 'g'),
        '\s*[(\[]\s*\y{{ places }}\s*[)\]]', ' ', 'g'),
        '\s*[-–—,|:/]\s*\y{{ places }}\s*(?=[-–—,|:/(\[]|$)', ' ', 'g'),
        '^\s*\y{{ places }}\s*[-–—,|:/]\s*', ' '),
    '\s*&\s*', ' and ', 'g'),
    '[-–—,|:/()\[\]._!*"]+', ' ', 'g'),
    '\s+', ' ', 'g')), ''), lower(trim({{ title }})))
{%- endmacro %}
